import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'

import App from './App'

const person = { id: 1, email: 'a@example.com', name: 'Asha', department: null }
type Reply = { status?: number; body: unknown }

function open(path: string, replies: Record<string, Reply>) {
  const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
    const reply = replies[`${options?.method ?? 'GET'} ${url}`]
    if (!reply) throw new Error(`Unexpected request: ${url}`)
    return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 })
  })
  vi.stubGlobal('fetch', fetchMock)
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

test.each(['CITIZEN', 'OFFICER'])('a %s cannot open the staff page', async (role) => {
  open('/staff', { 'GET /api/auth/me/': { body: { user: { ...person, role } } } })
  expect(await screen.findByText('Hello, Asha')).toBeTruthy()
  expect(screen.queryByText('Officers and departments')).toBeNull()
})

test('an admin sees officers and only open departments can be chosen', async () => {
  open('/staff', {
    'GET /api/auth/me/': { body: { user: { ...person, role: 'ADMIN' } } },
    'GET /api/admin/departments/': {
      body: [{ id: 1, name: 'Roads', is_active: true }, { id: 2, name: 'Old', is_active: false }],
    },
    'GET /api/admin/officers/': {
      body: [{ id: 5, name: 'Ravi', email: 'r@example.com', department: 1, department_name: 'Roads', is_active: true }],
    },
  })
  expect(await screen.findByRole('button', { name: 'Deactivate Ravi' })).toBeTruthy()
  expect(screen.getByRole('option', { name: 'Roads' })).toBeTruthy()
  expect(screen.queryByRole('option', { name: 'Old' })).toBeNull()
})

test('a server failure is explained', async () => {
  open('/', { 'GET /api/auth/me/': { status: 503, body: {} } })
  expect((await screen.findByRole('alert')).textContent).toContain('server is not available')
})

const emptyPage = { count: 0, next: null, previous: null, results: [] }
const complaint = {
  id: 7, number: 'SC-2026-000007', title: 'Deep pothole', category: 'Pothole / road', sub_type: 'Pothole',
  status: 'SUBMITTED', reported_at: '2026-12-29T14:30:00Z', description: 'Near the school', address: '',
  latitude: 23.02, longitude: 72.57, photos: [{ id: 3, kind: 'REPORT' }],
  history: [{ id: 1, action: 'REPORT', new_status: 'SUBMITTED', by: 'Citizen', created_at: '2026-12-29T14:30:00Z' }],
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
  expect((await screen.findByAltText('Report photo 1')).getAttribute('src')).toBe('/api/photos/3/')
  expect(screen.getByText(/8:00 pm/i)).toBeTruthy()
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
    'GET /api/complaints/?page=1': { body: emptyPage },
  })
  expect(await screen.findByText('Nothing here yet.')).toBeTruthy()
  expect(screen.queryByText('Report a problem')).toBeNull()
})
