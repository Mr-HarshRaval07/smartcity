import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'

import { api, type Category } from '../api'
import ComplaintMap, { type Position } from '../ComplaintMap'
import { ErrorMessage, Field, Form, Select, TextArea } from '../ui'

export default function ReportComplaint() {
  const navigate = useNavigate()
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
    <section className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-semibold">Report a problem</h1>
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
        <Field label="Title" name="title" maxLength={120} required />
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
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Where is it? Click the map to place a pin.</legend>
          <button type="button" className="underline" onClick={useMyLocation}>Use my location</button>
          <ComplaintMap position={position} onPick={setPosition} />
          <p role="status" className="text-sm">
            {position ? `Pin placed at ${position.lat.toFixed(5)}, ${position.lng.toFixed(5)}` : 'No pin yet.'}
          </p>
        </fieldset>
        <Field label="Address or landmark (optional)" name="address" maxLength={200} />
        <Field label="Photos (optional, up to 3, JPG or PNG, 5 MB each)" name="photos" type="file" accept="image/jpeg,image/png" multiple />
      </Form>
    </section>
  )
}
