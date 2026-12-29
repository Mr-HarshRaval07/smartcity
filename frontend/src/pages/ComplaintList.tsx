import { useEffect, useState } from 'react'
import { Link } from 'react-router'

import { api, type ComplaintRow, type Page } from '../api'
import { useAuth } from '../auth'
import { priorityNames, riskNames, showTime, statusNames } from '../format'
import { ErrorMessage, Select } from '../ui'

export default function ComplaintList() {
  const [page, setPage] = useState(1)
  const [show, setShow] = useState('')
  const [sort, setSort] = useState('')
  const isAdmin = useAuth().user?.role === 'ADMIN'
  const [data, setData] = useState<Page<ComplaintRow> | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let current = true
    api<Page<ComplaintRow>>(`complaints/?page=${page}&show=${show}${sort && `&sort=${sort}`}`)
      .then((result) => current && setData(result))
      .catch((problem: Error) => current && setError(problem.message))
    return () => { current = false }
  }, [page, show, sort])

  if (error) return <ErrorMessage>{error}</ErrorMessage>
  if (!data) return <p role="status">Loading…</p>
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h2 className="text-lg font-semibold">Complaints ({data.count})</h2>
        <div className="grid grid-cols-2 gap-4">
          {isAdmin && (
            <Select label="Order" value={sort} onChange={(event) => { setSort(event.target.value); setPage(1) }}>
              <option value="">Newest first</option>
              <option value="risk">Highest delay risk first</option>
            </Select>
          )}
          <Select label="Show" value={show} onChange={(event) => { setShow(event.target.value); setPage(1) }}>
            <option value="">All</option>
            <option value="OPEN">Open</option>
            <option value="OVERDUE">Overdue</option>
            {Object.entries(statusNames).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </Select>
        </div>
      </div>
      {data.count === 0 && <p>Nothing here yet.</p>}
      <ul className="divide-y divide-slate-300">
        {data.results.map((complaint) => (
          <li key={complaint.id} className="flex flex-wrap justify-between gap-2 py-3">
            <span>
              <Link className="font-medium underline" to={`/complaints/${complaint.id}`}>{complaint.title}</Link>
              <br />
              <span className="text-sm">{complaint.is_demo && <strong>Demo · </strong>}{complaint.number} · {complaint.category} · {showTime(complaint.reported_at)}</span>
            </span>
            <span className="text-right text-sm">
              <strong>{statusNames[complaint.status]}</strong>
              {complaint.priority && <><br />{priorityNames[complaint.priority]} priority</>}
              {complaint.risk_level && <><br />{riskNames[complaint.risk_level]} delay risk</>}
              {complaint.is_overdue && <><br /><strong className="text-red-800">Overdue</strong></>}
            </span>
          </li>
        ))}
      </ul>
      {(data.previous || data.next) && (
        <nav aria-label="Pages" className="flex gap-4">
          <button className="underline disabled:opacity-50" disabled={!data.previous} onClick={() => setPage(page - 1)}>Newer</button>
          <button className="underline disabled:opacity-50" disabled={!data.next} onClick={() => setPage(page + 1)}>Older</button>
        </nav>
      )}
    </section>
  )
}
