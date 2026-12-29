import { ChevronDown } from 'lucide-react'
import { type ReactNode, useEffect, useState } from 'react'

import { api, type Complaint, type Officer } from '../api'
import { priorityNames } from '../format'
import { ErrorMessage, Form, PhotoField, Select, TextArea } from '../ui'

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
    (officer) =>
      officer.is_active && officer.is_demo === complaint.is_demo &&
      officer.department === department.id && officer.id !== current?.id,
  )
  return (
    <>
      <Select label={`Officer from ${department.name}`} name="officer" required>
        <option value="">Choose…</option>
        {choices?.map((officer) => (
          <option key={officer.id} value={officer.id}>
            {officer.name}{officer.active_work !== null && ` (${officer.active_work} active)`}
          </option>
        ))}
      </Select>
      {choices?.length === 0 && <p className="text-sm">No other active officer in {department.name}.</p>}
    </>
  )
}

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
        <PhotoField label="Photos (1 to 3)" required />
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
        <PhotoField label="Photos (optional, up to 3)" />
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
    <section className="card overflow-hidden border-t-4 border-t-signal-400">
      <h2 className="px-5 pt-4 text-lg font-bold">Next step</h2>
      <div className="divide-y divide-slate-200">
        {offered.map(([action, { label, inputs }], index) => {
          const form = (
            // The status in the key gives a fresh form after every change.
            <Form
              key={`${action}-${complaint.status}`}
              submitLabel={label}
              look={action === 'reject' || action === 'return-proof' ? 'danger' : 'primary'}
              onSubmit={async (_, data) => {
                const photos = (data.getAll('photos') as File[]).filter((photo) => photo.size > 0)
                data.delete('photos')
                photos.forEach((photo) => data.append('photos', photo))
                onChange(await api<Complaint>(`complaints/${complaint.id}/${action}/`, 'POST', data))
              }}
            >
              {inputs?.(complaint)}
            </Form>
          )
          if (index === 0) return <div key={action} className="p-5 pt-3">{form}</div>
          // The other choices stay folded, so the main one is clear.
          return (
            <details key={`${action}-${complaint.status}`} className="group">
              <summary className="flex items-center justify-between px-5 py-3.5 font-semibold transition hover:bg-slate-50">
                {label}<ChevronDown size={18} aria-hidden className="transition group-open:rotate-180" />
              </summary>
              <div className="px-5 pb-5">{form}</div>
            </details>
          )
        })}
      </div>
    </section>
  )
}
