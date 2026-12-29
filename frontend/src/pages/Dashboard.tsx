import { CircleCheck, FolderOpen, Hourglass, type LucideIcon, TimerOff } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { api, type DashboardData } from '../api'
import { PriorityMark } from '../badges'
import { riskNames, showDuration } from '../format'
import { Button, ErrorMessage, Loading } from '../ui'

function showList() {
  const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  document.getElementById('complaints')?.scrollIntoView({ behavior: calm ? 'auto' : 'smooth' })
}

/** With `show`, the tile opens that list of complaints. */
function Tile({ label, value, icon: Icon, show, alert }: {
  label: string
  value: string | number
  icon: LucideIcon
  show?: string
  alert?: boolean
}) {
  return (
    <div className={`card relative p-5 ${show ? 'transition hover:-translate-y-0.5 hover:border-brand-600 hover:shadow-md' : ''}`}>
      <Icon size={22} aria-hidden className={`absolute top-5 right-5 ${alert ? 'text-red-700' : 'text-brand-600'}`} />
      <dt className="pr-8 text-sm text-slate-600">{label}</dt>
      <dd className={`mt-2 font-bold tracking-tight ${typeof value === 'number' ? 'text-4xl' : 'text-2xl'} ${alert ? 'text-red-800' : ''}`}>
        {show ? (
          <Link to={`/?show=${show}`} onClick={showList} className="after:absolute after:inset-0 after:rounded-2xl">{value}</Link>
        ) : value}
      </dd>
    </div>
  )
}

function CategoryChart({ rows }: { rows: DashboardData['open_by_category'] }) {
  return (
    <div aria-hidden="true">
      <ResponsiveContainer width="100%" height={rows.length * 36 + 8}>
        <BarChart data={rows} layout="vertical" margin={{ left: 0, right: 32, top: 4, bottom: 4 }}>
          <XAxis type="number" hide domain={[0, 'dataMax']} />
          <YAxis
            type="category"
            dataKey="name"
            width={120}
            axisLine={{ stroke: '#cbd5e1' }}
            tickLine={false}
            tick={{ fill: '#0f172a', fontSize: 14 }}
          />
          <Tooltip cursor={{ fill: '#f1f5f9' }} formatter={(value) => [value, 'Open complaints']} contentStyle={{ borderRadius: 10, border: '1px solid #cbd5e1' }} />
          <Bar dataKey="open" fill="#0f766e" barSize={18} radius={[0, 4, 4, 0]} isAnimationActive={false}>
            <LabelList dataKey="open" position="right" fill="#0f172a" fontSize={14} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function Queue({ rows, onChange }: { rows: DashboardData['queue']; onChange: () => Promise<void> }) {
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  async function assignNow() {
    setBusy(true)
    setMessage('')
    try {
      const { failed, queue } = await api<{ failed: number; queue: object[] }>('admin/queue/retry/', 'POST')
      await onChange()
      if (failed) setMessage('Automatic assignment failed. Open a complaint to assign it by hand. The server log has the reason.')
      else if (queue.length) setMessage('No officer has a free place for the complaints that are left.')
      else setMessage('Every complaint now has an officer.')
    } catch (problem) {
      setMessage((problem as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card min-w-0 p-5">
      <h3 className="font-bold">Waiting for an officer ({rows.length})</h3>
      <p className="mt-1 mb-3 text-sm text-slate-600">Assigned automatically, in this order, when an officer has a free place.</p>
      {rows.length === 0 && <p className="text-sm">Nothing is waiting.</p>}
      <ol className="divide-y divide-slate-200">
        {rows.slice(0, 8).map((row) => (
          <li key={row.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-100 text-sm font-bold text-brand-800">
              <span className="sr-only">Place </span>{row.place}
            </span>
            <span className="min-w-0 flex-1 basis-52">
              <Link className="link break-words" to={`/complaints/${row.id}`}>{row.title}</Link>
              <span className="mt-0.5 block text-sm text-slate-600">{row.department} · waiting {showDuration(row.waiting_seconds)}</span>
            </span>
            <span className="flex flex-wrap items-center gap-3 text-sm">
              <PriorityMark priority={row.priority} />
              {row.is_late && <span className="badge bg-amber-100 text-amber-900">Waited too long</span>}
            </span>
          </li>
        ))}
      </ol>
      {rows.length > 0 && <Button look="quiet" disabled={busy} onClick={assignNow}>Assign now</Button>}
      <p role="status" className="mt-2 text-sm">{message}</p>
      {rows.length > 8 && <p className="mt-2 text-sm">And {rows.length - 8} more. Choose the status Verified below to see them all.</p>}
    </div>
  )
}

function Workload({ officers, limit }: { officers: DashboardData['workload']; limit: number }) {
  return (
    <div className="card p-5">
      <h3 className="font-bold">Work for each officer</h3>
      <p className="mt-1 mb-3 text-sm text-slate-600">New work waits at {limit}, except High and Critical.</p>
      {officers.length === 0 && <p className="text-sm">No active officers.</p>}
      {/* A long list scrolls, so it can be reached with the keyboard too. */}
      <ul className="max-h-80 space-y-3 overflow-y-auto" tabIndex={0} aria-label="Work for each officer">
        {officers.map((officer) => (
          <li key={officer.id} className="flex items-center justify-between gap-3 pr-2 text-sm">
            <span className="min-w-0">
              <span className="block font-medium break-words">{officer.name}</span>
              <span className="text-slate-600">{officer.department_name}{!officer.is_active && ' · Deactivated, hand over on the Staff page'}</span>
            </span>
            <span className="flex shrink-0 items-center gap-2 font-bold tabular-nums">
              <span aria-hidden className="flex gap-1">
                {/* Work above the limit gets extra bars in another colour. */}
                {Array.from({ length: Math.max(limit, officer.active) }, (_, place) => (
                  <span
                    key={place}
                    className={`h-4 w-2.5 rounded-sm ${place >= officer.active ? 'bg-slate-200' : place < limit ? 'bg-brand-600' : 'bg-signal-500'}`}
                  />
                ))}
              </span>
              {officer.active} active
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function Dashboard() {
  const [data, setData] = useState<DashboardData | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(
    () => api<DashboardData>('admin/dashboard/').then(setData).catch((problem: Error) => setError(problem.message)),
    [],
  )
  useEffect(() => { void load() }, [load])

  if (error) return <ErrorMessage>{error}</ErrorMessage>
  if (!data) return <Loading />
  const { median_resolution_seconds: median } = data
  const categories = [...data.open_by_category].sort((a, b) => b.open - a.open)
  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold tracking-tight">Dashboard</h2>
        {data.demo > 0 && (
          <p className="rounded-full border border-dashed border-slate-400 bg-white px-4 py-1.5 text-sm font-semibold">
            Includes demo data: {data.demo} invented complaint{data.demo === 1 ? '' : 's'}.
          </p>
        )}
      </div>
      <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Tile label="Open" value={data.open} icon={FolderOpen} show="OPEN" />
        <Tile label="Overdue" value={data.overdue} icon={TimerOff} show="OVERDUE" alert={data.overdue > 0} />
        <Tile label="Resolved" value={data.resolved} icon={CircleCheck} show="RESOLVED" />
        <Tile label="Median time to resolve" value={median === null ? 'None yet' : showDuration(median)} icon={Hourglass} />
      </dl>
      <div className="grid items-start gap-5 lg:grid-cols-[2fr_1fr]">
        <Queue rows={data.queue} onChange={load} />
        <Workload officers={data.workload} limit={data.work_limit} />
      </div>
      <div className="grid gap-5 lg:grid-cols-[2fr_1fr]">
        <div className="card min-w-0 p-5">
          <h3 className="mb-3 font-bold">Open complaints by category</h3>
          <CategoryChart rows={categories} />
          <details className="mt-3">
            <summary className="link w-fit text-sm">Show as a table</summary>
            <table className="mt-3 text-sm">
              <thead><tr><th className="pr-8 text-left">Category</th><th className="text-right">Open</th></tr></thead>
              <tbody className="tabular-nums">
                {categories.map((row) => (
                  <tr key={row.name}><td className="pr-8">{row.name}</td><td className="text-right">{row.open}</td></tr>
                ))}
              </tbody>
            </table>
          </details>
        </div>
        <div className="card p-5">
          <h3 className="mb-4 font-bold">Open complaints by delay risk</h3>
          <dl className="space-y-4">
            {data.open_by_risk.map(({ level, open }) => (
              <div key={level ?? 'none'} className="grid grid-cols-[1fr_auto] gap-y-1.5">
                <dt>{level ? riskNames[level] : 'No estimate'}</dt>
                <dd className="font-bold tabular-nums">{open}</dd>
                <div aria-hidden className="col-span-2 h-2 overflow-hidden rounded-full bg-slate-200">
                  <div className="h-full rounded-full bg-brand-600" style={{ width: `${data.open ? (open / data.open) * 100 : 0}%` }} />
                </div>
              </div>
            ))}
          </dl>
          <p className="mt-5 text-sm text-slate-600">Predicted from New York City data. Not validated for Ahmedabad.</p>
        </div>
      </div>
    </section>
  )
}
