import { CircleCheck, FolderOpen, Hourglass, type LucideIcon, TimerOff } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { api, type DashboardData } from '../api'
import { riskNames, showDuration } from '../format'
import { ErrorMessage, Loading } from '../ui'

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

export default function Dashboard() {
  const [data, setData] = useState<DashboardData | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<DashboardData>('admin/dashboard/').then(setData).catch((problem: Error) => setError(problem.message))
  }, [])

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
