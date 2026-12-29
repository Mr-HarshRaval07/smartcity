import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { api, type User } from '../api'
import { useAuth } from '../auth'
import { Field, Form } from '../ui'

export function Login() {
  const { setUser } = useAuth()
  return (
    <section className="mx-auto max-w-sm space-y-4">
      <h1 className="text-2xl font-semibold">Log in</h1>
      <Form
        submitLabel="Log in"
        onSubmit={async (values) =>
          setUser((await api<{ user: User }>('auth/login/', 'POST', values)).user)
        }
      >
        <Field label="Email" name="email" type="email" autoComplete="username" required />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required />
      </Form>
      <p>
        <Link className="underline" to="/forgot-password">Forgot your password?</Link>
      </p>
      <p>
        New here? <Link className="underline" to="/sign-up">Create an account</Link>
      </p>
    </section>
  )
}

export function SignUp() {
  const { setUser } = useAuth()
  return (
    <section className="mx-auto max-w-sm space-y-4">
      <h1 className="text-2xl font-semibold">Create an account</h1>
      <Form
        submitLabel="Create account"
        onSubmit={async (values) =>
          setUser((await api<{ user: User }>('auth/register/', 'POST', values)).user)
        }
      >
        <Field label="Name" name="name" autoComplete="name" maxLength={150} required />
        <Field label="Email" name="email" type="email" autoComplete="username" required />
        <Field label="Password" name="password" type="password" autoComplete="new-password" minLength={8} required />
      </Form>
    </section>
  )
}

export function ForgotPassword() {
  const [message, setMessage] = useState('')
  return (
    <section className="mx-auto max-w-sm space-y-4">
      <h1 className="text-2xl font-semibold">Reset your password</h1>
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
    </section>
  )
}

export function ResetPassword() {
  const { uid, token } = useParams()
  const [message, setMessage] = useState('')
  return (
    <section className="mx-auto max-w-sm space-y-4">
      <h1 className="text-2xl font-semibold">Choose a new password</h1>
      {message ? (
        <p role="status">
          {message} <Link className="underline" to="/login">Log in</Link>
        </p>
      ) : (
        <Form
          submitLabel="Save password"
          onSubmit={async ({ password }) => {
            const data = { uid, token, password }
            setMessage((await api<{ detail: string }>('auth/password-reset/confirm/', 'POST', data)).detail)
          }}
        >
          <Field label="New password" name="password" type="password" autoComplete="new-password" minLength={8} required />
        </Form>
      )}
    </section>
  )
}
