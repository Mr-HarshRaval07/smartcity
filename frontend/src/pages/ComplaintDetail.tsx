import { ArrowLeft, Ban, Check, Hourglass, MapPin, X } from 'lucide-react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'

import { api, ApiError, type Complaint, type Status } from '../api'
import { CategoryIcon, DemoBadge, OverdueBadge, PriorityMark, StatusBadge } from '../badges'
import ComplaintMap from '../ComplaintMap'
import { showDuration, showTime, statusNames } from '../format'
import { ErrorMessage, Loading, usePageTitle } from '../ui'
import ComplaintActions from './ComplaintActions'
import PredictionPanel from './PredictionPanel'

const photoGroups = [
  ['REPORT', 'Report photos'],
  ['PROGRESS', 'Progress photos (staff only)'],
  ['PROOF', 'Proof photos'],
] as const

const eventNames: Record<string, string> = {
  reassign: 'Reassigned',
  'auto-assign': 'Assigned automatically',
  'hand-over': 'Back in the queue',
  'change-priority': 'Priority changed',
  'add-note': 'Note',
  'return-proof': 'Proof returned',
}

const stages = ['Reported', 'Verified', 'Assigned', 'Work done', 'Resolved']
const stagesDone: Record<Exclude<Status, 'REJECTED'>, number> = {
  SUBMITTED: 1, UNDER_REVIEW: 1, VERIFIED: 2, ASSIGNED: 3, IN_PROGRESS: 3, RESOLUTION_SUBMITTED: 4, RESOLVED: 5,
}

function Progress({ status }: { status: Status }) {
  if (status === 'REJECTED') {
    return (
      <p className="card flex items-center gap-3 p-5">
        <Ban size={20} aria-hidden className="shrink-0" />This report was rejected. The reason is in the timeline.
      </p>
    )
  }
  const done = stagesDone[status]
  return (
    <ol aria-label="Progress" className="card isolate flex p-5">
      {stages.map((stage, index) => {
        const isDone = index < done
        return (
          <li key={stage} aria-current={index === done ? 'step' : undefined} className="relative flex flex-1 flex-col items-center gap-2 text-center">
            {index > 0 && (
              <span aria-hidden className={`absolute top-4 right-1/2 h-1 w-full -translate-y-1/2 ${isDone ? 'bg-brand-600' : 'bg-slate-200'}`} />
            )}
            <span
              aria-hidden
              className={`relative z-10 grid size-8 place-items-center rounded-full text-sm font-bold ${
                isDone ? 'bg-brand-600 text-white' : index === done ? 'bg-signal-400 text-brand-900 ring-4 ring-signal-300/50' : 'bg-slate-200 text-slate-600'
              }`}
            >
              {isDone ? <Check size={18} /> : index + 1}
            </span>
            <span className={`text-xs sm:text-sm ${index <= done ? 'font-semibold' : 'text-slate-600'}`}>
              {stage}{isDone && <span className="sr-only"> (done)</span>}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

function Photos({ complaint }: { complaint: Complaint }) {
  const viewer = useRef<HTMLDialogElement>(null)
  const [large, setLarge] = useState<{ src: string; alt: string } | null>(null)
  return (
    <>
      {photoGroups.map(([kind, title]) => {
        const photos = complaint.photos.filter((photo) => photo.kind === kind)
        if (photos.length === 0) return null
        return (
          <section key={kind}>
            <h2 className="mb-3 text-lg font-bold">{title}</h2>
            <ul className="flex flex-wrap gap-3">
              {photos.map((photo, index) => {
                const image = { src: `/api/photos/${photo.id}/`, alt: `${title} ${index + 1}` }
                return (
                  <li key={photo.id}>
                    <button
                      className="block overflow-hidden rounded-xl border border-slate-300"
                      onClick={() => { setLarge(image); viewer.current?.showModal() }}
                    >
                      <img className="h-40 transition duration-300 hover:scale-105" {...image} />
                    </button>
                    {photo.submission_round > 0 && <span className="text-sm text-slate-600">Attempt {photo.submission_round}</span>}
                  </li>
                )
              })}
            </ul>
          </section>
        )
      })}
      {/* A click outside the photo, the button or Escape closes it. */}
      <dialog
        ref={viewer}
        aria-label="Photo"
        className="m-auto max-w-[95vw] rounded-2xl bg-transparent backdrop:bg-brand-900/85"
        onClick={(event) => { if (event.target === event.currentTarget) event.currentTarget.close() }}
      >
        {large && <img className="max-h-[88vh] rounded-2xl" src={large.src} alt={`${large.alt}, enlarged`} />}
        <button className="absolute top-3 right-3 grid focus-visible:-outline-offset-4 size-10 place-items-center rounded-full bg-white shadow-lg" aria-label="Close photo" onClick={() => viewer.current?.close()}>
          <X size={20} aria-hidden />
        </button>
      </dialog>
    </>
  )
}

/** How much of the time from assignment to deadline is gone. */
function DeadlineBar({ complaint }: { complaint: Complaint }) {
  const { assigned_at: start, deadline_at: end, remaining_seconds: left } = complaint
  if (!start || !end || left === null || complaint.resolved_at || complaint.status === 'REJECTED') return null
  const total = (Date.parse(end) - Date.parse(start)) / 1000
  const used = Math.round(Math.min(1, Math.max(0, 1 - left / total)) * 100)
  return (
    <div className="mt-5">
      <div className="h-2.5 overflow-hidden rounded-full bg-slate-200" role="meter" aria-label="Deadline time used" aria-valuemin={0} aria-valuemax={100} aria-valuenow={used}>
        <div className={`h-full rounded-full ${left < 0 ? 'bg-red-700' : 'bg-brand-600'}`} style={{ width: `${used}%` }} />
      </div>
      <p className="mt-1.5 text-sm text-slate-600">{used}% of the time from assignment to deadline used</p>
    </div>
  )
}

function deadlineText({ remaining_seconds: seconds, resolved_at, status }: Complaint) {
  if (resolved_at || status === 'REJECTED') return 'Closed'
  if (seconds === null) return 'Not assigned yet'
  return seconds < 0 ? `Overdue by ${showDuration(seconds)}` : `${showDuration(seconds)} left`
}

function Facts({ complaint }: { complaint: Complaint }) {
  const { admin } = complaint
  const facts: [string, ReactNode][] = [
    ['Priority', complaint.priority ? <PriorityMark priority={complaint.priority} short /> : 'Not set yet'],
    ['Time since report', complaint.elapsed_seconds === null ? 'Closed' : showDuration(complaint.elapsed_seconds)],
    ['Official deadline', complaint.deadline_at ? showTime(complaint.deadline_at) : 'Starts at assignment'],
    ['Time to deadline', deadlineText(complaint)],
  ]
  if (complaint.resolved_at) facts.push(['Resolved', showTime(complaint.resolved_at)])
  if (admin) {
    facts.push(['Department', admin.department.name])
    facts.push(['Officer', admin.officer ? `${admin.officer.name}${admin.officer.is_active ? '' : ' (deactivated)'}` : 'None'])
    facts.push(['Reported by', <>{admin.citizen}<span className="block text-sm font-normal text-slate-600">{admin.citizen_email}</span></>])
  }
  return (
    <div className="card p-5">
      <dl className="grid grid-cols-2 gap-5 lg:grid-cols-4">
        {facts.map(([name, value]) => (
          <div key={name} className="min-w-0">
            <dt className="text-sm text-slate-600">{name}</dt>
            <dd className="font-semibold break-words">{value}</dd>
          </div>
        ))}
      </dl>
      <DeadlineBar complaint={complaint} />
    </div>
  )
}

function QueueNotice({ complaint }: { complaint: Complaint }) {
  const queue = complaint.admin?.queue
  if (!queue) return null
  return (
    <section className="card flex gap-3 border-l-4 border-l-signal-400 p-5">
      <Hourglass size={22} aria-hidden className="mt-0.5 shrink-0 text-brand-700" />
      <div>
        <h2 className="font-bold">
          Waiting for an officer: number {queue.place} in the {complaint.admin!.department.name} queue
        </h2>
        <p className="mt-1 text-sm text-slate-700">
          Waiting {showDuration(queue.waiting_seconds)}.{' '}
          {queue.has_officers
            ? 'It is assigned automatically when an officer has a free place.'
            : 'This department has no active officer. Add one on the Staff page.'}
          {queue.is_late && ' It has waited longer than its time limit, so it has moved ahead of newer complaints.'}
        </p>
      </div>
    </section>
  )
}

export default function ComplaintDetail() {
  const { id } = useParams()
  const [complaint, setComplaint] = useState<Complaint | null>(null)
  const [error, setError] = useState('')
  // Counts up, so that two changes in a row show two messages. Zero hides it.
  const [saved, setSaved] = useState(0)
  usePageTitle(complaint?.title ?? 'Complaint')

  useEffect(() => {
    let current = true
    api<Complaint>(`complaints/${id}/`)
      .then((result) => current && setComplaint(result))
      .catch((problem: Error) => {
        if (!current) return
        const missing = problem instanceof ApiError && problem.status === 404
        setError(missing ? 'Complaint not found.' : problem.message)
      })
    return () => { current = false }
  }, [id])

  useEffect(() => {
    if (!saved) return
    const timer = setTimeout(() => setSaved(0), 5000)
    return () => clearTimeout(timer)
  }, [saved])

  if (error) return <ErrorMessage>{error}</ErrorMessage>
  if (!complaint) return <Loading rows={4} />
  return (
    <article className="space-y-6">
      <Link className="link inline-flex items-center gap-1.5" to="/"><ArrowLeft size={18} aria-hidden />Back to complaints</Link>
      <header className="flex gap-4">
        <CategoryIcon name={complaint.category} />
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold tracking-tight break-words sm:text-3xl">{complaint.title}</h1>
          <p className="mt-1 text-slate-600">{complaint.number} · {complaint.category}: {complaint.sub_type}</p>
          <p className="mt-3 flex flex-wrap gap-2">
            <StatusBadge status={complaint.status} />
            {complaint.is_overdue && <OverdueBadge />}
            {complaint.is_demo && <><DemoBadge /><span className="self-center text-sm text-slate-600">Not a real complaint</span></>}
          </p>
        </div>
      </header>
      <Progress status={complaint.status} />
      <QueueNotice complaint={complaint} />
      <Facts complaint={complaint} />
      {complaint.admin && <PredictionPanel complaint={complaint} />}
      <div className="grid items-start gap-6 lg:grid-cols-[5fr_3fr]">
        <div className="card min-w-0 space-y-6 p-5 max-lg:order-last">
          <section>
            <h2 className="mb-2 text-lg font-bold">What was reported</h2>
            <p className="break-words whitespace-pre-wrap">{complaint.description}</p>
          </section>
          <Photos complaint={complaint} />
          <section>
            <h2 className="mb-3 text-lg font-bold">Location</h2>
            {complaint.address && <p className="mb-3 flex gap-2"><MapPin size={20} aria-hidden className="shrink-0 text-brand-700" />{complaint.address}</p>}
            <ComplaintMap position={{ lat: complaint.latitude, lng: complaint.longitude }} />
          </section>
        </div>
        <div className="min-w-0 space-y-6">
          <ComplaintActions complaint={complaint} onChange={(changed) => { setComplaint(changed); setSaved(saved + 1) }} />
          <section className="card p-5">
            <h2 className="text-lg font-bold">Timeline</h2>
            <ol className="mt-4 ml-1.5 space-y-5 border-l-2 border-slate-200 pl-6">
              {complaint.history.map((event, index) => (
                <li key={event.id} className="relative">
                  <span
                    aria-hidden
                    className={`absolute top-1.5 -left-[31px] size-3 rounded-full ring-4 ring-white ${index === complaint.history.length - 1 ? 'bg-signal-500' : 'bg-brand-600'}`}
                  />
                  <strong>{eventNames[event.action] ?? statusNames[event.new_status]}</strong>
                  <br />
                  <span className="text-sm text-slate-600">{showTime(event.created_at)} · {event.by}</span>
                  {event.note && <p className="mt-1.5 rounded-lg bg-slate-100 px-3 py-2 text-sm break-words whitespace-pre-wrap">{event.note}</p>}
                </li>
              ))}
            </ol>
          </section>
        </div>
      </div>
      <div role="status">
        {saved > 0 && <p key={saved} className="pointer-events-none fixed inset-x-4 bottom-6 z-[1200] mx-auto flex w-fit animate-toast items-center gap-2 rounded-xl bg-brand-900 px-5 py-3 font-medium text-white shadow-xl">
          <Check size={20} aria-hidden className="text-signal-300" />Saved. Status: {statusNames[complaint.status]}
        </p>}
      </div>
    </article>
  )
}
