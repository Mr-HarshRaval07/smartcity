import { CalendarClock, ChevronDown, Hourglass, Info, TriangleAlert } from 'lucide-react'

import type { Complaint, Prediction } from '../api'
import { riskNames, showTime } from '../format'

const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const inputNames: Record<string, string> = { category: 'category', sub_type: 'type', weekday: 'weekday', hour: 'hour' }

function estimateText({ at_limit, estimated_days: days }: Prediction) {
  if (at_limit) return '60+ days'
  if (days < 1) return 'Less than 1 day'
  const rounded = Math.round(days)
  return `About ${rounded} day${rounded === 1 ? '' : 's'}`
}

/** Inputs that made a difference, most important first. */
function ranked(importance: Record<string, number>) {
  return Object.entries(importance)
    .filter(([, value]) => value > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([name]) => inputNames[name] ?? name)
    .join(', ')
}

function Values({ complaint, prediction }: { complaint: Complaint; prediction: Prediction }) {
  const { inputs, importance, later_than_deadline: later } = prediction
  const facts = [
    [Hourglass, 'Estimated total time', estimateText(prediction), 'Model estimate, counted from the report'],
    [
      TriangleAlert,
      'Delay risk',
      riskNames[prediction.risk_level] +
        (prediction.risk_probability === null ? '' : ` (${Math.round(prediction.risk_probability * 100)}%)`),
      'Chance of being unusually slow for its category. Not the chance of missing the deadline.',
    ],
    [
      CalendarClock,
      'Official deadline',
      complaint.deadline_at ? showTime(complaint.deadline_at) : 'Starts at assignment',
      'Set by priority, counted from the first assignment. Not a prediction.',
    ],
  ] as const
  return (
    <>
      <dl className="grid gap-4 sm:grid-cols-3">
        {facts.map(([Icon, name, value, help]) => (
          <div key={name} className="rounded-xl bg-brand-50 p-4">
            <dt className="flex items-center gap-2 text-sm font-medium text-brand-800"><Icon size={18} aria-hidden />{name}</dt>
            <dd>
              <strong className="mt-1 block text-xl">{value}</strong>
              <span className="text-sm text-slate-600">{help}</span>
            </dd>
          </div>
        ))}
      </dl>
      {later !== null && (
        <p>
          Comparison: report time plus the estimate falls {later ? 'after' : 'before'} the deadline.
        </p>
      )}
      <details className="group text-sm">
        <summary className="link inline-flex items-center gap-1">
          How this was worked out<ChevronDown size={16} aria-hidden className="transition group-open:rotate-180" />
        </summary>
        <div className="mt-3 space-y-1.5 text-slate-700">
        <p>
          Inputs used: {complaint.category}, {complaint.sub_type}, {weekdays[inputs.weekday]},{' '}
          {String(inputs.hour).padStart(2, '0')}:00 to {String(inputs.hour).padStart(2, '0')}:59
        </p>
        {importance && (
          <p>
            Most important inputs, for the model overall and not this complaint: {ranked(importance.estimate)} for
            the estimate; {ranked(importance.risk)} for delay risk.
          </p>
        )}
        <p>Model version {prediction.model_version}</p>
        </div>
      </details>
    </>
  )
}

export default function PredictionPanel({ complaint }: { complaint: Complaint }) {
  const prediction = complaint.admin?.prediction
  return (
    <section className="card space-y-4 p-5">
      <h2 className="text-lg font-bold">Prediction</h2>
      {prediction ? <Values complaint={complaint} prediction={prediction} /> : <p>No estimate available.</p>}
      <p className="flex items-center gap-2 text-sm font-medium"><Info size={18} aria-hidden className="shrink-0 text-brand-700" />Trained on New York City data. Not validated for Ahmedabad.</p>
    </section>
  )
}
