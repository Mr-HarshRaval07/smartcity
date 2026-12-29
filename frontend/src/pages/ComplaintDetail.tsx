import { type ReactNode, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'

import { api, ApiError, type Complaint } from '../api'
import ComplaintMap from '../ComplaintMap'
import { priorityNames, showDuration, showTime, statusNames } from '../format'
import { ErrorMessage } from '../ui'
import ComplaintActions from './ComplaintActions'
import PredictionPanel from './PredictionPanel'

const photoGroups = [
  ['REPORT', 'Report photos'],
  ['PROGRESS', 'Progress photos (staff only)'],
  ['PROOF', 'Proof photos'],
] as const

const eventNames: Record<string, string> = {
  reassign: 'Reassigned',
  'change-priority': 'Priority changed',
  'add-note': 'Note',
  'return-proof': 'Proof returned',
}

function Photos({ complaint }: { complaint: Complaint }) {
  return photoGroups.map(([kind, title]) => {
    const photos = complaint.photos.filter((photo) => photo.kind === kind)
    if (photos.length === 0) return null
    return (
      <section key={kind}>
        <h2 className="mb-2 text-lg font-semibold">{title}</h2>
        <ul className="flex flex-wrap gap-3">
          {photos.map((photo, index) => (
            <li key={photo.id}>
              <a href={`/api/photos/${photo.id}/`} target="_blank" rel="noreferrer">
                <img
                  className="h-40 rounded border border-slate-300"
                  src={`/api/photos/${photo.id}/`}
                  alt={`${title} ${index + 1}`}
                />
              </a>
              {photo.submission_round > 0 && <span className="text-sm">Attempt {photo.submission_round}</span>}
            </li>
          ))}
        </ul>
      </section>
    )
  })
}

function deadlineText({ remaining_seconds: seconds, resolved_at, status }: Complaint) {
  if (resolved_at || status === 'REJECTED') return 'Closed'
  if (seconds === null) return 'Not assigned yet'
  return seconds < 0 ? `Overdue by ${showDuration(seconds)}` : `${showDuration(seconds)} left`
}

function Facts({ complaint }: { complaint: Complaint }) {
  const { admin } = complaint
  const facts: [string, ReactNode][] = [
    ['Status', statusNames[complaint.status]],
    ['Priority', complaint.priority ? priorityNames[complaint.priority] : 'Not set yet'],
    ['Time since report', complaint.elapsed_seconds === null ? 'Closed' : showDuration(complaint.elapsed_seconds)],
    ['Official deadline', complaint.deadline_at ? showTime(complaint.deadline_at) : 'Starts at assignment'],
    ['Time to deadline', deadlineText(complaint)],
  ]
  if (complaint.resolved_at) facts.push(['Resolved', showTime(complaint.resolved_at)])
  if (admin) {
    facts.push(['Department', admin.department.name])
    facts.push(['Officer', admin.officer ? `${admin.officer.name}${admin.officer.is_active ? '' : ' (deactivated)'}` : 'None'])
    facts.push(['Reported by', `${admin.citizen} (${admin.citizen_email})`])
  }
  return (
    <dl className="grid grid-cols-2 gap-4 rounded border border-slate-300 p-4 sm:grid-cols-4">
      {facts.map(([name, value]) => (
        <div key={name} className="min-w-0">
          <dt className="text-sm">{name}</dt>
          <dd className="font-semibold break-words">{value}</dd>
        </div>
      ))}
    </dl>
  )
}

export default function ComplaintDetail() {
  const { id } = useParams()
  const [complaint, setComplaint] = useState<Complaint | null>(null)
  const [error, setError] = useState('')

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

  if (error) return <ErrorMessage>{error}</ErrorMessage>
  if (!complaint) return <p role="status">Loading…</p>
  return (
    <article className="space-y-6">
      <Link className="underline" to="/">Back to complaints</Link>
      <header>
        <p className="text-sm">{complaint.number}{complaint.is_demo && <strong> · Demo data, not a real complaint</strong>}</p>
        <h1 className="text-2xl font-semibold">{complaint.title}</h1>
        <p>{complaint.category}: {complaint.sub_type}</p>
      </header>
      {complaint.is_overdue && <p className="font-semibold text-red-800">This complaint is overdue.</p>}
      <Facts complaint={complaint} />
      {complaint.admin && <PredictionPanel complaint={complaint} />}
      <div className="grid gap-8 md:grid-cols-[2fr_1fr]">
        <div className="min-w-0 space-y-6">
          <p className="break-words whitespace-pre-wrap">{complaint.description}</p>
          <Photos complaint={complaint} />
          {complaint.address && <p>Address: {complaint.address}</p>}
          <ComplaintMap position={{ lat: complaint.latitude, lng: complaint.longitude }} />
        </div>
        <div className="min-w-0 space-y-8">
          <ComplaintActions complaint={complaint} onChange={setComplaint} />
          <section>
            <h2 className="text-lg font-semibold">Timeline</h2>
            <ol className="mt-2 space-y-3 border-l-2 border-slate-300 pl-4">
              {complaint.history.map((event) => (
                <li key={event.id}>
                  <strong>{eventNames[event.action] ?? statusNames[event.new_status]}</strong>
                  <br />
                  <span className="text-sm">{showTime(event.created_at)} · {event.by}</span>
                  {event.note && <p className="break-words whitespace-pre-wrap">{event.note}</p>}
                </li>
              ))}
            </ol>
          </section>
        </div>
      </div>
    </article>
  )
}
