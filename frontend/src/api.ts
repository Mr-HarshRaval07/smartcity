export type Role = 'CITIZEN' | 'OFFICER' | 'ADMIN'
export type User = { id: number; email: string; name: string; role: Role; department: string | null }
export type Department = { id: number; name: string; is_active: boolean }
export type Officer = {
  id: number
  email: string
  name: string
  department: number
  department_name: string
  is_active: boolean
}

export type Status =
  | 'SUBMITTED' | 'UNDER_REVIEW' | 'VERIFIED' | 'REJECTED'
  | 'ASSIGNED' | 'IN_PROGRESS' | 'RESOLUTION_SUBMITTED' | 'RESOLVED'
export type Category = { id: number; name: string; sub_types: { id: number; name: string }[] }
export type ComplaintRow = {
  id: number
  number: string
  title: string
  category: string
  sub_type: string
  status: Status
  reported_at: string
}
export type Complaint = ComplaintRow & {
  description: string
  latitude: number
  longitude: number
  address: string
  photos: { id: number; kind: 'REPORT' | 'PROGRESS' | 'PROOF' }[]
  history: { id: number; action: string; new_status: Status; by: string; created_at: string }[]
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
    const messages = Object.values(body).flat().filter((value) => typeof value === 'string')
    if (messages.length) return messages.join(' ')
  }
  return 'Something went wrong. Please try again.'
}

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
  if (!response.ok) throw new ApiError(response.status, errorMessage(body))
  return body as T
}
