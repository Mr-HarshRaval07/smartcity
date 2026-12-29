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
    ['Estimated total time', estimateText(prediction), 'Model estimate, counted from the report'],
    [
      'Delay risk',
      riskNames[prediction.risk_level] +
        (prediction.risk_probability === null ? '' : ` (${Math.round(prediction.risk_probability * 100)}%)`),
      'Chance of being unusually slow for its category. Not the chance of missing the deadline.',
    ],
    [
      'Official deadline',
      complaint.deadline_at ? showTime(complaint.deadline_at) : 'Starts at assignment',
      'Set by priority, counted from the first assignment. Not a prediction.',
    ],
  ]
  return (
    <>
      <dl className="grid gap-4 sm:grid-cols-3">
        {facts.map(([name, value, help]) => (
          <div key={name}>
            <dt className="text-sm">{name}</dt>
            <dd>
              <strong className="block text-lg">{value}</strong>
              <span className="text-sm">{help}</span>
            </dd>
          </div>
        ))}
      </dl>
      {later !== null && (
        <p>
          Comparison: report time plus the estimate falls {later ? 'after' : 'before'} the deadline.
        </p>
      )}
      <div className="space-y-1 text-sm">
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
    </>
  )
}

export default function PredictionPanel({ complaint }: { complaint: Complaint }) {
  const prediction = complaint.admin?.prediction
  return (
    <section className="space-y-4 rounded border border-slate-300 bg-slate-50 p-4">
      <h2 className="text-lg font-semibold">Prediction</h2>
      {prediction ? <Values complaint={complaint} prediction={prediction} /> : <p>No estimate available.</p>}
      <p className="text-sm font-medium">Trained on New York City data. Not validated for Ahmedabad.</p>
    </section>
  )
}
