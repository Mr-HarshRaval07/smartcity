import { Camera, CircleCheck, Route } from 'lucide-react'
import { type ReactNode, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'

import { api, type User } from '../api'
import { useAuth } from '../auth'
import { ErrorMessage, Field, Form, PasswordField, usePageTitle } from '../ui'

const steps = [
  [Camera, 'Report it', 'Add a photo and drop a pin on the map.'],
  [Route, 'Follow it', 'See each step, from review to repair, with the deadline.'],
  [CircleCheck, 'See it fixed', 'Work is closed only after an admin checks the proof.'],
] as const

function AccountPage({ title, children }: { title: string; children: ReactNode }) {
  usePageTitle(title)
  return (
    <div className="mx-auto grid max-w-4xl overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-lg md:grid-cols-2">
      <aside className="bg-brand-900 p-8 text-white max-md:order-last md:p-10">
        <p className="text-2xl font-bold tracking-tight text-balance">Broken road, dark street, blocked drain? Get it to the right people.</p>
        <ol className="mt-8 space-y-6">
          {steps.map(([Icon, name, text]) => (
            <li key={name} className="flex gap-4">
              <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-700 text-signal-300"><Icon size={20} aria-hidden /></span>
              <span><strong className="block">{name}</strong><span className="text-sm text-brand-100">{text}</span></span>
            </li>
          ))}
        </ol>
      </aside>
      <section className="space-y-5 p-6 sm:p-10">
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {children}
      </section>
    </div>
  )
}

export function Login() {
  const { expired, setUser } = useAuth()
  return (
    <AccountPage title="Log in">
      {expired && <p role="status" className="rounded-lg bg-amber-100 p-3 text-amber-900">Your session has ended. Log in again to continue.</p>}
      <Form
        submitLabel="Log in"
        onSubmit={async (values) =>
          setUser((await api<{ user: User }>('auth/login/', 'POST', values)).user)
        }
      >
        <Field label="Email" name="email" type="email" autoComplete="username" required />
        <PasswordField label="Password" name="password" autoComplete="current-password" required />
      </Form>
      <p>
        <Link className="link" to="/forgot-password">Forgot your password?</Link>
      </p>
      <p>
        New here? <Link className="link" to="/sign-up">Create an account</Link>
      </p>
    </AccountPage>
  )
}

export function SignUp() {
  const { setUser } = useAuth()
  return (
    <AccountPage title="Create an account">
      <Form
        submitLabel="Create account"
        onSubmit={async (values) =>
          setUser((await api<{ user: User }>('auth/register/', 'POST', values)).user)
        }
      >
        <Field label="Name" name="name" autoComplete="name" maxLength={150} required />
        <Field label="Email" name="email" type="email" autoComplete="username" required />
        <PasswordField label="Password" name="password" autoComplete="new-password" minLength={8} required />
      </Form>
      <p className="text-sm">
        Already have an account? <Link className="link" to="/login">Log in</Link>
      </p>
    </AccountPage>
  )
}

export function ForgotPassword() {
  const [message, setMessage] = useState('')
  return (
    <AccountPage title="Reset your password">
      {message ? (
        <p role="status">{message}</p>
      ) : (
        <Form
          submitLabel="Send reset link"
          onSubmit={async (values) =>
            setMessage((await api<{ detail: string }>('auth/password-reset/', 'POST', values)).detail)
          }
        >
          <Field label="Email" name="email" type="email" autoComplete="username" required />
        </Form>
      )}
    </AccountPage>
  )
}

export function ResetPassword() {
  const { pathname, hash } = useLocation()
  const navigate = useNavigate()
  const { refresh } = useAuth()
  const [link, setLink] = useState('')
  const [message, setMessage] = useState('')
  // The link ends in #uid/token. Browsers keep that part to themselves, so it never reaches a
  // server log. It is also taken out of the address bar and the history once it has been read.
  if (hash && hash !== link) {
    setLink(hash)
    setMessage('')
  }
  useEffect(() => { if (hash) void navigate(pathname, { replace: true }) }, [hash, navigate, pathname])
  const [uid, token] = link.slice(1).split('/')

  return (
    <AccountPage title="Choose a new password">
      {!token ? (
        <>
          <ErrorMessage>This link is not complete. Open it from the email again.</ErrorMessage>
          <p><Link className="link" to="/forgot-password">Ask for a new link</Link></p>
        </>
      ) : message ? (
        <p role="status">
          {message} <Link className="link" to="/login">Log in</Link>
        </p>
      ) : (
        <Form
          submitLabel="Save password"
          onSubmit={async ({ password }) => {
            const data = { uid, token, password }
            setMessage((await api<{ detail: string }>('auth/password-reset/confirm/', 'POST', data)).detail)
            // A new password ends every session of that person, perhaps this one too.
            await refresh().catch(() => {})
          }}
        >
          <PasswordField label="New password" name="password" autoComplete="new-password" minLength={8} required />
        </Form>
      )}
    </AccountPage>
  )
}
