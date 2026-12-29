import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'

import App from './App'

const person = { id: 1, email: 'a@example.com', name: 'Asha', department: null, is_demo: false }
type Reply = { status?: number; body: unknown }

function open(path: string, replies: Record<string, Reply>) {
  const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
    const reply = replies[`${options?.method ?? 'GET'} ${url}`]
    if (!reply) throw new Error(`Unexpected request: ${url}`)
    return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 })
  })
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
  return fetchMock
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  document.cookie = 'csrftoken=; max-age=0'
})

test('a visitor logs in and the request carries the CSRF token', async () => {
  document.cookie = 'csrftoken=abc123'
  const fetchMock = open('/', {
    'GET /api/auth/me/': { body: { user: null } },
    'POST /api/auth/login/': { body: { user: { ...person, role: 'CITIZEN' } } },
  })
  fireEvent.change(await screen.findByLabelText('Email'), { target: { value: 'a@example.com' } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret-words' } })
  fireEvent.click(screen.getByRole('button', { name: 'Log in' }))
  expect(await screen.findByText('Hello, Asha')).toBeTruthy()
  const options = fetchMock.mock.calls[1][1]!
  expect(options.headers).toMatchObject({ 'X-CSRFToken': 'abc123' })
  expect(JSON.parse(options.body as string)).toEqual({ email: 'a@example.com', password: 'secret-words' })
})

test('a login error from the server is shown', async () => {
  open('/login', {
    'GET /api/auth/me/': { body: { user: null } },
    'POST /api/auth/login/': { status: 400, body: { detail: 'Incorrect email or password.' } },
  })
  fireEvent.submit((await screen.findByRole('button', { name: 'Log in' })).closest('form')!)
  expect((await screen.findByRole('alert')).textContent).toBe('Incorrect email or password.')
})

test('logging out works when the session has already ended', async () => {
  const replies: Record<string, Reply> = {
    'GET /api/auth/me/': { body: { user: { ...person, role: 'CITIZEN' } } },
    'GET /api/complaints/?page=1&show=': { body: emptyPage },
    'POST /api/auth/logout/': { status: 403, body: { detail: 'Authentication credentials were not provided.' } },
  }
  open('/', replies)
  await screen.findByText('Hello, Asha')
  replies['GET /api/auth/me/'] = { body: { user: null } }
  fireEvent.click(screen.getByRole('button', { name: 'Log out' }))
  expect(await screen.findByRole('heading', { name: 'Log in' })).toBeTruthy()
})

test.each(['CITIZEN', 'OFFICER'])('a %s cannot open the staff page', async (role) => {
  open('/staff', { 'GET /api/auth/me/': { body: { user: { ...person, role } } } })
  expect(await screen.findByText('Hello, Asha')).toBeTruthy()
  expect(screen.queryByText('Officers and departments')).toBeNull()
})

test('an admin sees officers and only open departments can be chosen, then moves one', async () => {
  const fetchMock = open('/staff', {
    'GET /api/auth/me/': { body: { user: { ...person, role: 'ADMIN' } } },
    'PATCH /api/admin/officers/5/': { body: {} },
    'GET /api/admin/departments/': {
      body: [{ id: 1, name: 'Roads', is_active: true }, { id: 3, name: 'Water', is_active: true }, { id: 2, name: 'Old', is_active: false }],
    },
    'GET /api/admin/officers/': {
      body: [{ id: 5, name: 'Ravi', email: 'r@example.com', department: 1, department_name: 'Roads', is_active: true, is_demo: true, active_work: 2 }],
    },
  })
  expect(await screen.findByRole('button', { name: 'Deactivate Ravi' })).toBeTruthy()
  expect(screen.getAllByRole('option', { name: 'Roads' })).toHaveLength(2)
  expect(screen.queryByRole('option', { name: 'Old' })).toBeNull()
  fireEvent.change(screen.getByLabelText('Department of Ravi'), { target: { value: '3' } })
  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
    '/api/admin/officers/5/', expect.objectContaining({ method: 'PATCH', body: '{"department":3}' }),
  ))
})

test('a server failure is explained', async () => {
  open('/', { 'GET /api/auth/me/': { status: 503, body: {} } })
  expect((await screen.findByRole('alert')).textContent).toContain('server is not available')
})

const emptyPage = { count: 0, next: null, previous: null, results: [] }
const complaint = {
  id: 7, number: 'SC-2026-000007', title: 'Deep pothole', category: 'Pothole / road', sub_type: 'Pothole',
  status: 'SUBMITTED', reported_at: '2026-12-29T14:30:00Z', description: 'Near the school', address: '',
  priority: '', risk_level: null, is_demo: true, deadline_at: null, is_overdue: false, assigned_at: null, resolved_at: null,
  elapsed_seconds: 183900, remaining_seconds: null, actions: [] as string[], admin: null as object | null,
  latitude: 23.02, longitude: 72.57, photos: [{ id: 3, kind: 'REPORT', submission_round: 0 }],
  history: [{ id: 1, action: 'REPORT', new_status: 'SUBMITTED', by: 'Citizen', note: '', created_at: '2026-12-29T14:30:00Z' }],
}

test('a citizen reports a problem with a pin', async () => {
  const fetchMock = open('/report', {
    'GET /api/auth/me/': { body: { user: { ...person, role: 'CITIZEN' } } },
    'GET /api/categories/': {
      body: [{ id: 1, name: 'Garbage', sub_types: [{ id: 5, name: 'Missed collection' }, { id: 6, name: 'Dumping' }] }],
    },
    'POST /api/complaints/': { status: 201, body: { id: 7, number: 'SC-2026-000007' } },
    'GET /api/complaints/7/': { body: complaint },
  })
  fireEvent.change(await screen.findByLabelText('Title'), { target: { value: 'Deep pothole' } })
  await screen.findByRole('option', { name: 'Garbage' })
  fireEvent.change(screen.getByLabelText('Category'), { target: { value: '1' } })
  fireEvent.change(screen.getByLabelText('Type'), { target: { value: '6' } })
  fireEvent.change(screen.getByLabelText('What is wrong?'), { target: { value: 'Near the school' } })
  const send = screen.getByRole('button', { name: 'Send report' })

  fireEvent.submit(send.closest('form')!)
  expect((await screen.findByRole('alert')).textContent).toBe('Mark the place on the map.')

  fireEvent.click(screen.getByRole('button', { name: 'Put pin at map centre' }))
  await waitFor(() => expect(send).toHaveProperty('disabled', false))
  fireEvent.submit(send.closest('form')!)
  expect(await screen.findByRole('heading', { name: 'Deep pothole' })).toBeTruthy()
  const [, options] = fetchMock.mock.calls.find(([, options]) => options?.method === 'POST')!
  const sent = options!.body as FormData
  expect(options!.headers).not.toHaveProperty('Content-Type')
  expect([sent.get('sub_type'), sent.get('latitude'), sent.get('longitude')]).toEqual(['6', '23.022500', '72.571400'])
})

test('a complaint shows its photo and India time', async () => {
  open('/complaints/7', {
    'GET /api/auth/me/': { body: { user: { ...person, role: 'CITIZEN' } } },
    'GET /api/complaints/7/': { body: complaint },
  })
  expect((await screen.findByAltText('Report photos 1')).getAttribute('src')).toBe('/api/photos/3/')
  expect(screen.getByText(/8:00 pm/i)).toBeTruthy()
  expect(screen.getByText('2 days 3 hours')).toBeTruthy()
  expect(screen.getByText('Not assigned yet')).toBeTruthy()
  expect(screen.queryByText('Next step')).toBeNull()
})

test('someone else’s complaint is not found, and officers cannot report', async () => {
  open('/complaints/8', {
    'GET /api/auth/me/': { body: { user: { ...person, role: 'CITIZEN' } } },
    'GET /api/complaints/8/': { status: 404, body: { detail: 'No match' } },
  })
  expect((await screen.findByRole('alert')).textContent).toBe('Complaint not found.')
  cleanup()
  open('/report', {
    'GET /api/auth/me/': { body: { user: { ...person, role: 'OFFICER' } } },
    'GET /api/complaints/?page=1&show=': { body: emptyPage },
  })
  expect(await screen.findByText('Nothing here yet.')).toBeTruthy()
  expect(screen.queryByText('Report a problem')).toBeNull()
})

test('an admin assigns only active officers from the right department', async () => {
  const admin = { citizen: 'Asha', citizen_email: 'a@example.com', department: { id: 1, name: 'Roads' }, officer: null, queue: null, prediction: null }
  const queue = { place: 2, waiting_seconds: 90000, is_late: false, has_officers: true }
  const verified = { ...complaint, status: 'VERIFIED', priority: 'LOW', actions: ['assign', 'change-priority'], admin: { ...admin, queue } }
  const officer = { id: 5, name: 'Ravi', email: 'r@example.com', department: 1, department_name: 'Roads', is_active: true, is_demo: true, active_work: 2 }
  const fetchMock = open('/complaints/7', {
    'GET /api/auth/me/': { body: { user: { ...person, role: 'ADMIN' } } },
    'GET /api/complaints/7/': { body: verified },
    'GET /api/admin/officers/': {
      body: [officer, { ...officer, id: 6, name: 'Gone', is_active: false }, { ...officer, id: 8, name: 'Water', department: 2 }, { ...officer, id: 9, name: 'Real', is_demo: false }],
    },
    'POST /api/complaints/7/assign/': {
      body: {
        ...verified, status: 'ASSIGNED', actions: [], deadline_at: '2026-12-31T14:30:00Z',
        remaining_seconds: -7200, is_overdue: true, admin: { ...admin, officer },
      },
    },
  })
  await screen.findByRole('option', { name: 'Ravi (2 active)' })
  expect(screen.getByText('No estimate available.')).toBeTruthy()
  expect(screen.getByText('Waiting for an officer: number 2 in the Roads queue')).toBeTruthy()
  expect(screen.queryByRole('option', { name: 'Gone' })).toBeNull()
  expect(screen.queryByRole('option', { name: 'Water' })).toBeNull()
  expect(screen.queryByRole('option', { name: 'Real' })).toBeNull()
  fireEvent.change(screen.getByLabelText('Officer from Roads'), { target: { value: '5' } })
  fireEvent.submit(screen.getByRole('button', { name: 'Assign' }).closest('form')!)
  expect(await screen.findByText('Overdue by 2 hours')).toBeTruthy()
  const [, options] = fetchMock.mock.calls.find(([, options]) => options?.method === 'POST')!
  expect((options!.body as FormData).get('officer')).toBe('5')
})

test('the prediction panel labels each value and shows the New York notice', async () => {
  const prediction = {
    estimated_days: 60, at_limit: true, later_than_deadline: true, risk_level: 'HIGH', risk_probability: 0.52,
    inputs: { category: 'road', sub_type: 'pothole', weekday: 1, hour: 9 }, model_version: '1.0',
    importance: { estimate: { sub_type: 0.6, hour: 0 }, risk: { hour: 0.1, sub_type: 0.2 } },
  }
  const admin = {
    citizen: 'Asha', citizen_email: 'a@example.com', department: { id: 1, name: 'Roads' }, officer: null, queue: null, prediction,
  }
  open('/complaints/7', {
    'GET /api/auth/me/': { body: { user: { ...person, role: 'ADMIN' } } },
    'GET /api/complaints/7/': { body: { ...complaint, admin } },
  })
  expect(await screen.findByText('60+ days')).toBeTruthy()
  expect(screen.getByText('High (52%)')).toBeTruthy()
  expect(screen.getByText(/falls after the deadline/)).toBeTruthy()
  expect(screen.getByText(/Tuesday, 09:00 to 09:59/)).toBeTruthy()
  expect(screen.getByText(/type for the estimate; type, hour for delay risk/)).toBeTruthy()
  expect(screen.getByText('Trained on New York City data. Not validated for Ahmedabad.')).toBeTruthy()
})

test('the admin home shows the dashboard numbers and labels demo data', async () => {
  open('/', {
    'GET /api/auth/me/': { body: { user: { ...person, role: 'ADMIN' } } },
    'GET /api/complaints/?page=1&show=': { body: { ...emptyPage, count: 1, results: [complaint] } },
    'GET /api/complaints/?page=1&show=OVERDUE': { body: { ...emptyPage, count: 1, results: [{ ...complaint, title: 'Late repair' }] } },
    'GET /api/admin/dashboard/': {
      body: {
        open: 14, overdue: 5, resolved: 6, median_resolution_seconds: 183900, demo: 20,
        open_by_category: [{ name: 'Tree', open: 2 }, { name: 'Garbage', open: 12 }],
        open_by_risk: [{ level: 'HIGH', open: 3 }, { level: null, open: 11 }],
        queue: [{ id: 9, title: 'Side lane', department: 'Roads', priority: 'LOW', place: 1, waiting_seconds: 950400, is_late: true }],
        workload: [{ id: 5, name: 'Ravi', department_name: 'Roads', active: 3 }], work_limit: 3,
      },
    },
  })
  expect(await screen.findByText('Includes demo data: 20 invented complaints.', {}, { timeout: 15000 })).toBeTruthy()
  expect(screen.getByText('Overdue', { selector: 'dt' }).nextSibling?.textContent).toBe('5')
  expect(screen.getByText('2 days 3 hours')).toBeTruthy()
  expect(screen.getByText('No estimate').nextSibling?.textContent).toBe('11')
  expect(screen.getByText('Demo')).toBeTruthy()

  expect(screen.getByRole('link', { name: 'Side lane' }).getAttribute('href')).toBe('/complaints/9')
  expect(screen.getByText('Roads · waiting 11 days')).toBeTruthy()
  expect(screen.getByText('Waited too long')).toBeTruthy()
  expect(screen.getByText('3 active')).toBeTruthy()

  // jsdom has neither of these.
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  Element.prototype.scrollIntoView = vi.fn()
  fireEvent.click(screen.getByRole('link', { name: '5' }))
  expect(await screen.findByText('Late repair')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Overdue' }).getAttribute('aria-pressed')).toBe('true')
}, 20000)
