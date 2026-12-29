import { type ReactNode, useEffect, useState } from 'react'

import { api, type Complaint, type Officer } from '../api'
import { priorityNames } from '../format'
import { ErrorMessage, Field, Form, Select, TextArea } from '../ui'

function PrioritySelect({ current }: { current: string }) {
  return (
    <Select label="Priority" name="priority" required>
      <option value="">Choose…</option>
      {Object.entries(priorityNames)
        .filter(([value]) => value !== current)
        .map(([value, name]) => <option key={value} value={value}>{name}</option>)}
    </Select>
  )
}

function OfficerSelect({ complaint }: { complaint: Complaint }) {
  const [officers, setOfficers] = useState<Officer[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api<Officer[]>('admin/officers/').then(setOfficers).catch((problem: Error) => setError(problem.message))
  }, [])

  if (error) return <ErrorMessage>{error}</ErrorMessage>
  const { department, officer: current } = complaint.admin!
  const choices = officers?.filter(
    (officer) => officer.is_active && officer.department === department.id && officer.id !== current?.id,
  )
  return (
    <>
      <Select label={`Officer from ${department.name}`} name="officer" required>
        <option value="">Choose…</option>
        {choices?.map((officer) => <option key={officer.id} value={officer.id}>{officer.name}</option>)}
      </Select>
      {choices?.length === 0 && <p className="text-sm">No other active officer in {department.name}.</p>}
    </>
  )
}

const photosField = (label: string, required = false) => (
  <Field label={label} name="photos" type="file" accept="image/jpeg,image/png" multiple required={required} />
)

/** The label and inputs for each action the server can offer. */
const forms: Record<string, { label: string; inputs?: (complaint: Complaint) => ReactNode }> = {
  'start-review': { label: 'Start review' },
  verify: { label: 'Verify', inputs: () => <PrioritySelect current="" /> },
  reject: { label: 'Reject', inputs: () => <TextArea label="Reason (the citizen will see this)" name="note" maxLength={1000} required /> },
  assign: { label: 'Assign', inputs: (complaint) => <OfficerSelect complaint={complaint} /> },
  reassign: { label: 'Reassign', inputs: (complaint) => <OfficerSelect complaint={complaint} /> },
  'start-work': { label: 'Start work' },
  'submit-proof': {
    label: 'Submit proof',
    inputs: () => (
      <>
        <TextArea label="What was done?" name="note" maxLength={1000} required />
        {photosField('Photos (1 to 3)', true)}
      </>
    ),
  },
  approve: { label: 'Approve and resolve' },
  'return-proof': { label: 'Return proof', inputs: () => <TextArea label="What still needs doing?" name="note" maxLength={1000} required /> },
  'add-note': {
    label: 'Add note',
    inputs: () => (
      <>
        <TextArea label="Note (staff only)" name="note" maxLength={1000} required />
        {photosField('Photos (optional, up to 3)')}
      </>
    ),
  },
  'change-priority': { label: 'Change priority', inputs: (complaint) => <PrioritySelect current={complaint.priority} /> },
}

export default function ComplaintActions({ complaint, onChange }: {
  complaint: Complaint
  onChange: (complaint: Complaint) => void
}) {
  // Follows the order above, so the main step comes first.
  const offered = Object.entries(forms).filter(([action]) => complaint.actions.includes(action))
  if (offered.length === 0) return null
  return (
    <section className="space-y-6">
      <h2 className="text-lg font-semibold">Next step</h2>
      {offered.map(([action, { label, inputs }]) => (
        // The status in the key gives a fresh form after every change.
        <Form
          key={`${action}-${complaint.status}`}
          submitLabel={label}
          onSubmit={async (_, data) => {
            const photos = (data.getAll('photos') as File[]).filter((photo) => photo.size > 0)
            data.delete('photos')
            photos.forEach((photo) => data.append('photos', photo))
            onChange(await api<Complaint>(`complaints/${complaint.id}/${action}/`, 'POST', data))
          }}
        >
          {inputs?.(complaint)}
        </Form>
      ))}
    </section>
  )
}
