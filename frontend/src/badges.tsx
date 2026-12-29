import {
  BadgeCheck, Ban, CircleCheck, CircleDot, ClipboardCheck, Clock, Construction, Droplets, Landmark, Lightbulb,
  type LucideIcon, MapPin, Search, TrafficCone, Trash2, TreeDeciduous, TriangleAlert, UserCheck, Waves,
} from 'lucide-react'

import type { Priority, RiskLevel, Status } from './api'
import { priorityNames, riskNames, statusNames } from './format'

const statusStyles: Record<Status, [LucideIcon, string]> = {
  SUBMITTED: [CircleDot, 'bg-slate-200 text-slate-700'],
  UNDER_REVIEW: [Search, 'bg-sky-100 text-sky-900'],
  VERIFIED: [BadgeCheck, 'bg-indigo-100 text-indigo-900'],
  REJECTED: [Ban, 'bg-stone-200 text-stone-800'],
  ASSIGNED: [UserCheck, 'bg-violet-100 text-violet-900'],
  IN_PROGRESS: [Construction, 'bg-amber-100 text-amber-900'],
  RESOLUTION_SUBMITTED: [ClipboardCheck, 'bg-brand-100 text-brand-800'],
  RESOLVED: [CircleCheck, 'bg-green-100 text-green-900'],
}

export function StatusBadge({ status }: { status: Status }) {
  const [Icon, style] = statusStyles[status]
  return <span className={`badge ${style}`}><Icon size={14} aria-hidden />{statusNames[status]}</span>
}

export function OverdueBadge() {
  return <span className="badge bg-red-700 text-white"><Clock size={14} aria-hidden />Overdue</span>
}

export function DemoBadge() {
  return <span className="badge border border-dashed border-slate-400 text-slate-600">Demo</span>
}

const priorityBars: Record<Priority, number> = { LOW: 1, MEDIUM: 2, HIGH: 3, CRITICAL: 4 }

/** Shown as bars and a word, so it never depends on colour. */
export function PriorityMark({ priority, short }: { priority: Priority; short?: boolean }) {
  const filled = priorityBars[priority]
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="flex h-3.5 items-end gap-0.5" aria-hidden>
        {[1, 2, 3, 4].map((bar) => (
          <span
            key={bar}
            className={`w-1 rounded-sm ${bar > filled ? 'bg-slate-300' : filled === 4 ? 'bg-red-700' : 'bg-slate-700'}`}
            style={{ height: `${bar * 25}%` }}
          />
        ))}
      </span>
      {priorityNames[priority]}{!short && ' priority'}
    </span>
  )
}

export function RiskMark({ level }: { level: RiskLevel }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <TriangleAlert size={14} aria-hidden className={level === 'HIGH' ? 'text-red-700' : 'text-slate-500'} />
      {riskNames[level]} delay risk
    </span>
  )
}

const categoryIcons: Record<string, LucideIcon> = {
  'Pothole / road': Construction,
  Garbage: Trash2,
  Streetlight: Lightbulb,
  'Water leakage': Droplets,
  Drainage: Waves,
  'Traffic signal': TrafficCone,
  Tree: TreeDeciduous,
  'Public property': Landmark,
}

export function CategoryIcon({ name }: { name: string }) {
  const Icon = categoryIcons[name] ?? MapPin
  return (
    <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand-100 text-brand-700" aria-hidden>
      <Icon size={22} />
    </span>
  )
}
