import { LocateFixed, MapPin } from 'lucide-react'
import { type ReactNode, useEffect, useState } from 'react'
import { useNavigate } from 'react-router'

import { api, type Category } from '../api'
import ComplaintMap, { type Position } from '../ComplaintMap'
import { Button, ErrorMessage, Field, Form, PhotoField, Select, TextArea, usePageTitle } from '../ui'

function Part({ number, title, children }: { number: number; title: string; children: ReactNode }) {
  return (
    <fieldset className="card space-y-4 p-5 sm:p-6">
      <legend className="float-left mb-4 flex w-full items-center gap-3 text-lg font-bold">
        <span aria-hidden className="grid size-8 place-items-center rounded-full bg-brand-700 text-sm text-white">{number}</span>
        {title}
      </legend>
      <div className="clear-both space-y-4">{children}</div>
    </fieldset>
  )
}

export default function ReportComplaint() {
  const navigate = useNavigate()
  usePageTitle('Report a problem')
  const [categories, setCategories] = useState<Category[]>([])
  const [category, setCategory] = useState('')
  const [position, setPosition] = useState<Position | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<Category[]>('categories/').then(setCategories).catch((problem: Error) => setError(problem.message))
  }, [])

  function useMyLocation() {
    setError('')
    if (!navigator.geolocation) return setError('This browser cannot share your location. Use the map instead.')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => setPosition({ lat: coords.latitude, lng: coords.longitude }),
      () => setError('Your location is not available. Use the map instead.'),
      { enableHighAccuracy: true, timeout: 10000 },
    )
  }

  const subTypes = categories.find((item) => String(item.id) === category)?.sub_types ?? []

  return (
    <section className="mx-auto max-w-3xl space-y-5">
      <header>
        <h1 className="text-3xl font-bold tracking-tight">Report a problem</h1>
        <p className="mt-1 text-slate-600">A clear photo and an exact pin help the right team find it quickly.</p>
      </header>
      <ErrorMessage>{error}</ErrorMessage>
      <Form
        submitLabel="Send report"
        onSubmit={async (_, data) => {
          if (!position) throw new Error('Mark the place on the map.')
          const photos = (data.getAll('photos') as File[]).filter((photo) => photo.size > 0)
          if (photos.length > 3) throw new Error('Add at most 3 photos.')
          data.delete('photos')
          photos.forEach((photo) => data.append('photos', photo))
          data.set('latitude', position.lat.toFixed(6))
          data.set('longitude', position.lng.toFixed(6))
          const { id } = await api<{ id: number }>('complaints/', 'POST', data)
          await navigate(`/complaints/${id}`)
        }}
      >
        <Part number={1} title="What is the problem?">
          <Field label="Title" name="title" maxLength={120} placeholder="For example: deep pothole near the bus stop" required />
          <div className="grid gap-4 sm:grid-cols-2">
            <Select label="Category" value={category} onChange={(event) => setCategory(event.target.value)} required>
              <option value="">Choose…</option>
              {categories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
            <Select key={category} label="Type" name="sub_type" disabled={!category} required>
              {subTypes.length !== 1 && <option value="">Choose…</option>}
              {subTypes.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </div>
          <TextArea label="What is wrong?" name="description" maxLength={2000} required />
        </Part>
        <Part number={2} title="Where is it?">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-600">Click the map to place a pin.</p>
            <Button type="button" look="quiet" onClick={useMyLocation}><LocateFixed size={18} aria-hidden />Use my location</Button>
          </div>
          <ComplaintMap position={position} onPick={setPosition} />
          <p role="status" className={`flex items-center gap-2 text-sm font-medium ${position ? 'text-brand-700' : 'text-slate-600'}`}>
            <MapPin size={18} aria-hidden />
            {position ? `Pin placed at ${position.lat.toFixed(5)}, ${position.lng.toFixed(5)}` : 'No pin yet.'}
          </p>
          <Field label="Address or landmark (optional)" name="address" maxLength={200} />
        </Part>
        <Part number={3} title="Add photos">
          <PhotoField label="Photos (optional, up to 3, JPG or PNG, 5 MB each)" />
        </Part>
      </Form>
    </section>
  )
}
