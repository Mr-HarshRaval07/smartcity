import { useEffect, useState } from 'react'
import { Link } from 'react-router'

import { api, type ComplaintRow, type Page } from '../api'
import { showTime, statusNames } from '../format'
import { ErrorMessage } from '../ui'

export default function ComplaintList() {
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Page<ComplaintRow> | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let current = true
    api<Page<ComplaintRow>>(`complaints/?page=${page}`)
      .then((result) => current && setData(result))
      .catch((problem: Error) => current && setError(problem.message))
    return () => { current = false }
  }, [page])

  if (error) return <ErrorMessage>{error}</ErrorMessage>
  if (!data) return <p role="status">Loading…</p>
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Complaints ({data.count})</h2>
      {data.count === 0 && <p>Nothing here yet.</p>}
      <ul className="divide-y divide-slate-300">
        {data.results.map((complaint) => (
          <li key={complaint.id} className="flex flex-wrap justify-between gap-2 py-3">
            <span>
              <Link className="font-medium underline" to={`/complaints/${complaint.id}`}>{complaint.title}</Link>
              <br />
              <span className="text-sm">{complaint.number} · {complaint.category} · {showTime(complaint.reported_at)}</span>
            </span>
            <strong className="text-sm">{statusNames[complaint.status]}</strong>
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
