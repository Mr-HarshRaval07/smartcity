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
  if (data !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(`/api/${path}`, {
    method,
    headers,
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  const body: unknown = response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, errorMessage(body))
  return body as T
}
