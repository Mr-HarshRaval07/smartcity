import { cleanup, fireEvent, render, screen } from '@testing-library/react'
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
