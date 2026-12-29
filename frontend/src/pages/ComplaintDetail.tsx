import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'

import { api, ApiError, type Complaint } from '../api'
import ComplaintMap from '../ComplaintMap'
import { showTime, statusNames } from '../format'
import { ErrorMessage } from '../ui'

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
        <p className="text-sm">{complaint.number}</p>
        <h1 className="text-2xl font-semibold">{complaint.title}</h1>
        <p>{complaint.category}: {complaint.sub_type}</p>
        <p className="mt-2">Status: <strong>{statusNames[complaint.status]}</strong></p>
      </header>
      <div className="grid gap-8 md:grid-cols-[2fr_1fr]">
        <div className="space-y-4">
          <p className="whitespace-pre-wrap">{complaint.description}</p>
          {complaint.photos.length > 0 && (
            <ul className="flex flex-wrap gap-3">
              {complaint.photos.map((photo, index) => (
                <li key={photo.id}>
                  <a href={`/api/photos/${photo.id}/`} target="_blank" rel="noreferrer">
                    <img className="h-40 rounded border border-slate-300" src={`/api/photos/${photo.id}/`} alt={`Report photo ${index + 1}`} />
                  </a>
                </li>
              ))}
            </ul>
          )}
          {complaint.address && <p>Address: {complaint.address}</p>}
          <ComplaintMap position={{ lat: complaint.latitude, lng: complaint.longitude }} />
        </div>
        <section>
          <h2 className="text-lg font-semibold">Timeline</h2>
          <ol className="mt-2 space-y-3 border-l-2 border-slate-300 pl-4">
            {complaint.history.map((event) => (
              <li key={event.id}>
                <strong>{statusNames[event.new_status]}</strong>
                <br />
                <span className="text-sm">{showTime(event.created_at)} · {event.by}</span>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </article>
  )
}
