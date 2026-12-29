import { ChevronLeft, ChevronRight, Inbox } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { api, type ComplaintRow, type Page } from '../api'
import { useAuth } from '../auth'
import { CategoryIcon, DemoBadge, OverdueBadge, PriorityMark, RiskMark, StatusBadge } from '../badges'
import { showTime, statusNames } from '../format'
import { Button, ErrorMessage, Loading, Select } from '../ui'

const views = [['', 'All'], ['OPEN', 'Open'], ['OVERDUE', 'Overdue']]

function Row({ complaint }: { complaint: ComplaintRow }) {
  return (
    <li className="card relative flex gap-4 p-4 transition hover:-translate-y-0.5 hover:border-brand-600 hover:shadow-md">
      <CategoryIcon name={complaint.category} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-start justify-between gap-2">
          {/* The link covers the whole card. */}
          <Link className="font-semibold break-words after:absolute after:inset-0 after:rounded-2xl" to={`/complaints/${complaint.id}`}>
            {complaint.title}
          </Link>
          <span className="flex flex-wrap gap-1.5">
            {complaint.is_demo && <DemoBadge />}
            {complaint.is_overdue && <OverdueBadge />}
            <StatusBadge status={complaint.status} />
          </span>
        </div>
        <p className="mt-1 text-sm text-slate-600">{complaint.number} · {complaint.category} · {showTime(complaint.reported_at)}</p>
        {(complaint.priority || complaint.risk_level) && (
          <p className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-700">
            {complaint.priority && <PriorityMark priority={complaint.priority} />}
            {complaint.risk_level && <RiskMark level={complaint.risk_level} />}
          </p>
        )}
      </div>
    </li>
  )
}

export default function ComplaintList() {
  // Kept in the address, so the back button returns to the same list.
  const [params, setParams] = useSearchParams()
  const page = Number(params.get('page')) || 1
  const show = params.get('show') ?? ''
  const sort = params.get('sort') ?? ''
  const isAdmin = useAuth().user?.role === 'ADMIN'
  const request = `complaints/?${new URLSearchParams({ page: String(page), show, ...(sort && { sort }) })}`
  const [loaded, setLoaded] = useState<{ request: string; data?: Page<ComplaintRow>; error?: string } | null>(null)

  useEffect(() => {
    let current = true
    api<Page<ComplaintRow>>(request)
      .then((data) => current && setLoaded({ request, data }))
      .catch((problem: Error) => current && setLoaded({ request, error: problem.message }))
    return () => { current = false }
  }, [request])

  function change(changes: Record<string, string>) {
    const next = new URLSearchParams(params)
    next.delete('page')
    Object.entries(changes).forEach(([name, value]) => (value ? next.set(name, value) : next.delete(name)))
    setParams(next)
  }

  const data = loaded?.data
  return (
    <section id="complaints" className="scroll-mt-28 space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h2 className="text-xl font-bold tracking-tight">Complaints{data && ` (${data.count})`}</h2>
        <div className="flex flex-wrap items-end gap-3">
          <div role="group" aria-label="Show" className="flex rounded-lg border border-slate-300 bg-white p-1">
            {views.map(([value, name]) => (
              <button
                key={name}
                aria-pressed={show === value}
                className={`rounded-md px-3.5 py-1.5 text-sm font-semibold transition ${show === value ? 'bg-brand-700 text-white' : 'text-slate-700 hover:bg-slate-100'}`}
                onClick={() => change({ show: value })}
              >
                {name}
              </button>
            ))}
          </div>
          <Select label="Status" value={show in statusNames ? show : ''} onChange={(event) => change({ show: event.target.value })}>
            <option value="">Any status</option>
            {Object.entries(statusNames).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </Select>
          {isAdmin && (
            <Select label="Order" value={sort} onChange={(event) => change({ sort: event.target.value })}>
              <option value="">Newest first</option>
              <option value="risk">Highest delay risk first</option>
            </Select>
          )}
        </div>
      </div>
      <ErrorMessage>{loaded?.error}</ErrorMessage>
      {!loaded && <Loading />}
      {data?.count === 0 && (
        <div className="card flex flex-col items-center gap-3 border-dashed p-10 text-center text-slate-600">
          <Inbox size={36} aria-hidden className="text-slate-400" />
          <p>Nothing here yet.</p>
        </div>
      )}
      {data && (
        <ul className={`space-y-3 transition-opacity ${loaded.request === request ? '' : 'opacity-50'}`} aria-busy={loaded.request !== request}>
          {data.results.map((complaint) => <Row key={complaint.id} complaint={complaint} />)}
        </ul>
      )}
      {data && (data.previous || data.next) && (
        <nav aria-label="Pages" className="flex items-center justify-center gap-4">
          <Button look="quiet" disabled={!data.previous} onClick={() => change({ page: String(page - 1) })}><ChevronLeft size={18} aria-hidden />Newer</Button>
          <span className="text-sm">Page {page}</span>
          <Button look="quiet" disabled={!data.next} onClick={() => change({ page: String(page + 1) })}>Older<ChevronRight size={18} aria-hidden /></Button>
        </nav>
      )}
    </section>
  )
}
