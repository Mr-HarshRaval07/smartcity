import { useEffect, useState } from 'react'
import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { api, type DashboardData } from '../api'
import { riskNames, showDuration } from '../format'
import { ErrorMessage } from '../ui'

function Tile({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded border border-slate-300 p-4">
      <dt className="text-sm">{label}</dt>
      <dd className="text-2xl font-semibold">{value}</dd>
    </div>
  )
}

function CategoryChart({ rows }: { rows: DashboardData['open_by_category'] }) {
  return (
    <div aria-hidden="true">
      <ResponsiveContainer width="100%" height={rows.length * 32 + 8}>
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
          <Tooltip cursor={{ fill: '#f1f5f9' }} formatter={(value) => [value, 'Open complaints']} />
          <Bar dataKey="open" fill="#257de0" barSize={18} radius={[0, 4, 4, 0]} isAnimationActive={false}>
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
  if (!data) return <p role="status">Loading…</p>
  const { median_resolution_seconds: median } = data
  const categories = [...data.open_by_category].sort((a, b) => b.open - a.open)
  return (
    <section className="space-y-6">
      <h2 className="text-lg font-semibold">Dashboard</h2>
      {data.demo > 0 && (
        <p className="font-semibold">
          Includes demo data: {data.demo} invented complaint{data.demo === 1 ? '' : 's'}.
        </p>
      )}
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Tile label="Open" value={data.open} />
        <Tile label="Overdue" value={data.overdue} />
        <Tile label="Resolved" value={data.resolved} />
        <Tile label="Median time to resolve" value={median === null ? 'None yet' : showDuration(median)} />
      </dl>
      <div className="grid gap-8 md:grid-cols-[2fr_1fr]">
        <div className="min-w-0">
          <h3 className="mb-2 font-semibold">Open complaints by category</h3>
          <CategoryChart rows={categories} />
          <details>
            <summary className="cursor-pointer text-sm underline">Show as a table</summary>
            <table className="mt-2 text-sm">
              <thead><tr><th className="pr-8 text-left">Category</th><th className="text-right">Open</th></tr></thead>
              <tbody className="tabular-nums">
                {categories.map((row) => (
                  <tr key={row.name}><td className="pr-8">{row.name}</td><td className="text-right">{row.open}</td></tr>
                ))}
              </tbody>
            </table>
          </details>
        </div>
        <div>
          <h3 className="mb-2 font-semibold">Open complaints by delay risk</h3>
          <table className="w-full">
            <tbody className="divide-y divide-slate-300 tabular-nums">
              {data.open_by_risk.map(({ level, open }) => (
                <tr key={level ?? 'none'}>
                  <td className="py-2">{level ? riskNames[level] : 'No estimate'}</td>
                  <td className="py-2 text-right font-semibold">{open}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-sm">Predicted from New York City data. Not validated for Ahmedabad.</p>
        </div>
      </div>
    </section>
  )
}
