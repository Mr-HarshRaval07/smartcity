export type Role = 'CITIZEN' | 'OFFICER' | 'ADMIN'
export type User = { id: number; email: string; name: string; role: Role; department: string | null; is_demo: boolean }
export type Department = { id: number; name: string; is_active: boolean }
export type Officer = {
  id: number
  email: string
  name: string
  department: number
  department_name: string
  is_active: boolean
  is_demo: boolean
  /** Complaints being worked on now. Only in the list of officers. */
  active_work: number | null
  /** Proofs that an admin has not approved or returned yet. Only in the list of officers. */
  proofs_waiting: number | null
}
export type CategoryDepartment = { id: number; name: string; department: number }
export type StaffChange = { id: number; admin: string; note: string; created_at: string }

export type Status =
  | 'SUBMITTED' | 'UNDER_REVIEW' | 'VERIFIED' | 'REJECTED'
  | 'ASSIGNED' | 'IN_PROGRESS' | 'RESOLUTION_SUBMITTED' | 'RESOLVED'
export type Priority = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW'
export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH'
export type Prediction = {
  estimated_days: number
  at_limit: boolean
  later_than_deadline: boolean | null
  risk_level: RiskLevel
  risk_probability: number | null
  inputs: { category: string; sub_type: string; weekday: number; hour: number }
  importance: { estimate: Record<string, number>; risk: Record<string, number> } | null
  model_version: string
}
export type Category = { id: number; name: string; sub_types: { id: number; name: string }[] }
export type ComplaintRow = {
  id: number
  number: string
  title: string
  category: string
  sub_type: string
  status: Status
  priority: Priority | ''
  reported_at: string
  deadline_at: string | null
  is_overdue: boolean
  /** Admins only. */
  risk_level: RiskLevel | null
  is_demo: boolean
}
export type Complaint = ComplaintRow & {
  description: string
  latitude: number
  longitude: number
  address: string
  assigned_at: string | null
  resolved_at: string | null
  elapsed_seconds: number | null
  remaining_seconds: number | null
  photos: { id: number; kind: 'REPORT' | 'PROGRESS' | 'PROOF'; submission_round: number }[]
  history: { id: number; action: string; new_status: Status; by: string; note: string; created_at: string }[]
  /** What the signed-in person may do now. The server decides. */
  actions: string[]
  admin: null | {
    citizen: string
    citizen_email: string
    department: { id: number; name: string }
    officer: { id: number; name: string; is_active: boolean } | null
    /** Only while the complaint waits for an officer. */
    queue: { place: number; waiting_seconds: number; is_late: boolean; has_officers: boolean } | null
    prediction: Prediction | null
  }
}
export type DashboardData = {
  open: number
  overdue: number
  resolved: number
  median_resolution_seconds: number | null
  open_by_category: { name: string; open: number }[]
  open_by_risk: { level: RiskLevel | null; open: number }[]
  /** Complaints waiting for an officer, with the place in their own department's queue. */
  queue: {
    id: number
    title: string
    department: string
    priority: Priority
    place: number
    waiting_seconds: number
    is_late: boolean
  }[]
  workload: { id: number; name: string; department_name: string; active: number; is_active: boolean }[]
  work_limit: number
  demo: number
}
export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] }

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

function csrfToken() {
  return document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? ''
}

// Django REST Framework returns {detail: "..."} or {field: ["...", "..."]}.
function errorMessage(body: unknown) {
  if (body && typeof body === 'object') {
    const messages = Object.entries(body).flatMap(([field, value]) =>
      [value].flat().filter((text) => typeof text === 'string').map((text) => {
        // "This field may not be blank." means nothing unless the field is named.
        const name = field.charAt(0).toUpperCase() + field.slice(1).replaceAll('_', ' ')
        return /\bthis (field|value)\b/i.test(text) ? `${name}: ${text}` : text
      }))
    if (messages.length) return [...new Set(messages)].join(' ')
  }
  return 'Something went wrong. Please try again.'
}

/** Called after any 403, which may mean that the session has ended. Set by App. */
export const session = { refused: () => {} }

export async function api<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  if (method !== 'GET') headers['X-CSRFToken'] = csrfToken()
  // For a form with files, the browser sets the content type itself.
  const isForm = data instanceof FormData
  if (data !== undefined && !isForm) headers['Content-Type'] = 'application/json'
  const response = await fetch(`/api/${path}`, {
    method,
    headers,
    body: isForm ? data : data === undefined ? undefined : JSON.stringify(data),
  })
  const body: unknown = response.status === 204 ? null : await response.json().catch(() => null)
  if (response.status === 403) session.refused()
  if (!response.ok) throw new ApiError(response.status, errorMessage(body))
  return body as T
}
