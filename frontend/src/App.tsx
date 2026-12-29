import { lazy, type ReactNode, Suspense, useEffect, useState } from 'react'
import { Link, Navigate, Route, Routes } from 'react-router'

import { api, type Role, type User } from './api'
import { AuthContext, useAuth } from './auth'
import { ForgotPassword, Login, ResetPassword, SignUp } from './pages/AccountPages'
import ComplaintDetail from './pages/ComplaintDetail'
import ComplaintList from './pages/ComplaintList'
import ManageStaff from './pages/ManageStaff'
import ReportComplaint from './pages/ReportComplaint'
import { ErrorMessage, linkButton } from './ui'

// Loaded only for admins, because the chart library is large.
const Dashboard = lazy(() => import('./pages/Dashboard'))

const roleNames: Record<Role, string> = { CITIZEN: 'Citizen', OFFICER: 'Officer', ADMIN: 'Admin' }

function Home() {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Hello, {user.name}</h1>
      {user.is_demo && (
        <p className="rounded border border-slate-400 bg-slate-50 p-3">
          This is a shared demo account. Photos you add are replaced with a placeholder, and other visitors can read what you type.
        </p>
      )}
      <p>
        You are signed in as: {roleNames[user.role]}
        {user.department && `, ${user.department}`}
      </p>
      {user.role === 'ADMIN' && (
        <>
          <Link className="underline" to="/staff">Manage officers and departments</Link>
          <Suspense fallback={<p role="status">Loading…</p>}><Dashboard /></Suspense>
        </>
      )}
      {user.role === 'CITIZEN' && (
        <p><Link className={linkButton} to="/report">Report a problem</Link></p>
      )}
      <ComplaintList />
    </section>
  )
}

/** Hides pages for convenience only. The server checks every request itself. */
function Only({ role, children }: { role: Role; children: ReactNode }) {
  const { user } = useAuth()
  return user?.role === role ? children : <Navigate to="/" replace />
}

function SignedIn({ children }: { children: ReactNode }) {
  return useAuth().user ? children : <Navigate to="/login" replace />
}

function SignedOut({ children }: { children: ReactNode }) {
  return useAuth().user ? <Navigate to="/" replace /> : children
}

function Header() {
  const { user, setUser } = useAuth()
  const [error, setError] = useState('')

  async function logOut() {
    try {
      await api('auth/logout/', 'POST')
      setUser(null)
    } catch (problem) {
      setError((problem as Error).message)
    }
  }

  return (
    <header className="border-b border-slate-300">
      <div className="mx-auto flex max-w-5xl items-center justify-between p-4">
        <Link to="/" className="text-xl font-semibold">SmartCity</Link>
        {user && <button className="underline" onClick={logOut}>Log out</button>}
      </div>
      <ErrorMessage>{error}</ErrorMessage>
    </header>
  )
}

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')

  useEffect(() => {
    api<{ user: User | null }>('auth/me/')
      .then((data) => {
        setUser(data.user)
        setState('ready')
      })
      .catch(() => setState('failed'))
  }, [])

  return (
    <AuthContext value={{ user, setUser }}>
      <div className="min-h-screen text-slate-900">
        <Header />
        <main className="mx-auto max-w-5xl p-4 py-8">
          {state === 'loading' && <p role="status">Loading…</p>}
          {state === 'failed' && <ErrorMessage>The server is not available. Please try again later.</ErrorMessage>}
          {state === 'ready' && (
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="/login" element={<SignedOut><Login /></SignedOut>} />
              <Route path="/sign-up" element={<SignedOut><SignUp /></SignedOut>} />
              <Route path="/forgot-password" element={<ForgotPassword />} />
              <Route path="/reset-password/:uid/:token" element={<ResetPassword />} />
              <Route path="/staff" element={<Only role="ADMIN"><ManageStaff /></Only>} />
              <Route path="/report" element={<Only role="CITIZEN"><ReportComplaint /></Only>} />
              <Route path="/complaints/:id" element={<SignedIn><ComplaintDetail /></SignedIn>} />
              <Route path="*" element={<p>Page not found.</p>} />
            </Routes>
          )}
        </main>
      </div>
    </AuthContext>
  )
}
