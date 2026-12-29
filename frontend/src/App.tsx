import { Building2, Info, LogOut, Plus } from 'lucide-react'
import { lazy, type ReactNode, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, Navigate, NavLink, Route, Routes, useLocation } from 'react-router'

import { api, type Role, session, type User } from './api'
import { AuthContext, useAuth } from './auth'
import ErrorBoundary from './ErrorBoundary'
import logo from './logo.svg'
import { ForgotPassword, Login, ResetPassword, SignUp } from './pages/AccountPages'
import ComplaintDetail from './pages/ComplaintDetail'
import ComplaintList from './pages/ComplaintList'
import ManageStaff from './pages/ManageStaff'
import ReportComplaint from './pages/ReportComplaint'
import { ErrorMessage, Loading, usePageTitle } from './ui'

// Loaded only for admins, because the chart library is large.
const Dashboard = lazy(() => import('./pages/Dashboard'))

const intro: Record<Role, string> = {
  CITIZEN: 'Tell the city what needs fixing, then follow it until it is done.',
  OFFICER: 'These are the complaints assigned to you.',
  ADMIN: 'Review new reports, assign officers and watch the deadlines.',
}

const navStyle = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 text-sm font-medium transition ${isActive ? 'bg-brand-700 text-white' : 'text-brand-100 hover:bg-brand-800 hover:text-white'}`

const roleNames: Record<Role, string> = { CITIZEN: 'Citizen', OFFICER: 'Officer', ADMIN: 'Admin' }

function ToLogin() {
  const { expired } = useAuth()
  const { pathname } = useLocation()
  // After an expired session, logging in returns to the same page. After logging out, it does not.
  return <Navigate to="/login" replace state={expired ? { from: pathname } : null} />
}

function Home() {
  const { user } = useAuth()
  usePageTitle(user?.role === 'ADMIN' ? 'Dashboard' : 'Complaints')
  if (!user) return <ToLogin />
  return (
    <div className="space-y-8">
      <section className="relative overflow-hidden rounded-3xl bg-brand-900 p-6 text-white sm:p-8">
        <Building2 size={190} strokeWidth={1} aria-hidden className="absolute -right-4 -bottom-10 text-brand-700 max-sm:hidden" />
        <div className="relative flex flex-wrap items-center justify-between gap-5 sm:pr-48">
          <div>
            <h1 className="text-3xl font-bold tracking-tight">Hello, {user.name}</h1>
            <p className="mt-1 text-brand-100">{intro[user.role]}</p>
          </div>
          {user.role === 'CITIZEN' && (
            <Link className="btn btn-accent" to="/report"><Plus size={20} aria-hidden />Report a problem</Link>
          )}
        </div>
      </section>
      {user.is_demo && (
        <p className="flex gap-3 rounded-xl border border-dashed border-slate-400 bg-white p-4 text-sm">
          <Info size={20} aria-hidden className="shrink-0 text-brand-700" />
          This is a shared demo account. Photos you add are replaced with a placeholder, and other visitors can read what you type.
        </p>
      )}
      {user.role === 'ADMIN' && (
        <ErrorBoundary><Suspense fallback={<Loading />}><Dashboard /></Suspense></ErrorBoundary>
      )}
      <ComplaintList />
    </div>
  )
}

/** Hides pages for convenience only. The server checks every request itself. */
function Only({ role, children }: { role: Role; children: ReactNode }) {
  const { user } = useAuth()
  if (!user) return <ToLogin />
  return user.role === role ? children : <Navigate to="/" replace />
}

function SignedIn({ children }: { children: ReactNode }) {
  return useAuth().user ? children : <ToLogin />
}

function SignedOut({ children }: { children: ReactNode }) {
  const from = (useLocation().state as { from?: string } | null)?.from
  return useAuth().user ? <Navigate to={from ?? '/'} replace /> : children
}

function NotFound() {
  usePageTitle('Page not found')
  return <p className="card p-8 text-center">Page not found. <Link className="link" to="/">Go to the start</Link></p>
}

function Header() {
  const { user, setUser } = useAuth()
  const [error, setError] = useState('')

  async function logOut() {
    try {
      await api('auth/logout/', 'POST')
      setUser(null)
    } catch (problem) {
      // The session may have ended already. Then there is nothing left to log out of.
      const now = await api<{ user: User | null }>('auth/me/').catch(() => null)
      if (now && !now.user) setUser(null)
      else setError((problem as Error).message)
    }
  }

  return (
    <header className="sticky top-0 z-[1100] bg-brand-900 text-white shadow-md">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-1 px-4 py-3">
        <Link to="/" className="flex items-center gap-2.5 text-lg font-bold tracking-tight">
          <img src={logo} alt="" className="size-8" />SmartCity
        </Link>
        {user && (
          <>
            <nav aria-label="Main" className="flex gap-1 max-sm:order-last max-sm:w-full">
              <NavLink to="/" end className={navStyle}>{user.role === 'ADMIN' ? 'Dashboard' : 'Complaints'}</NavLink>
              {user.role === 'CITIZEN' && <NavLink to="/report" className={navStyle}>New report</NavLink>}
              {user.role === 'ADMIN' && <NavLink to="/staff" className={navStyle}>Staff</NavLink>}
            </nav>
            <div className="ml-auto flex items-center gap-3 text-sm">
              <span className="text-right leading-tight max-sm:hidden">
                <span className="block font-semibold">{user.name}</span>
                <span className="text-brand-200">{roleNames[user.role]}{user.department && `, ${user.department}`}</span>
              </span>
              <button className="flex items-center gap-2 rounded-lg px-3 py-2 font-medium text-brand-100 transition hover:bg-brand-800 hover:text-white" onClick={logOut}>
                <LogOut size={18} aria-hidden />Log out
              </button>
            </div>
          </>
        )}
      </div>
      <ErrorMessage>{error}</ErrorMessage>
    </header>
  )
}

export default function App() {
  const [{ user, expired }, setSession] = useState<{ user: User | null; expired: boolean }>({ user: null, expired: false })
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')

  const { pathname } = useLocation()

  const main = useRef<HTMLElement>(null)
  const lastPath = useRef(pathname)

  // A new page starts at the top, for the eye and for the keyboard and screen reader.
  useEffect(() => {
    if (lastPath.current === pathname) return
    lastPath.current = pathname
    document.documentElement.scrollTop = 0
    main.current?.focus({ preventScroll: true })
  }, [pathname])

  const setUser = useCallback((user: User | null) => setSession({ user, expired: false }), [])

  const refresh = useCallback(async () => {
    const { user: now } = await api<{ user: User | null }>('auth/me/')
    setSession((old) => {
      if (now?.id === old.user?.id) return old
      return { user: now, expired: !now }
    })
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state changes only after the request
    refresh().then(() => setState('ready')).catch(() => setState('failed'))
    // Any refused request leads to one question to the server, which is never itself refused.
    // So an ended session is noticed on every page, and this cannot repeat forever.
    const check = () => { refresh().catch(() => {}) }
    // Someone may have logged out, or in as someone else, in another tab.
    const onReturn = () => { if (document.visibilityState === 'visible') check() }
    session.refused = check
    document.addEventListener('visibilitychange', onReturn)
    return () => {
      session.refused = () => {}
      document.removeEventListener('visibilitychange', onReturn)
    }
  }, [refresh])

  const auth = useMemo(() => ({ user, expired, setUser, refresh }), [user, expired, setUser, refresh])

  return (
    <AuthContext value={auth}>
      <div className="min-h-screen">
        <Header />
        <main key={pathname} ref={main} tabIndex={-1} className="mx-auto outline-none max-w-6xl animate-rise px-4 py-6 sm:py-10">
          {state === 'loading' && <Loading />}
          {state === 'failed' && <ErrorMessage>The server is not available. Please try again later.</ErrorMessage>}
          {state === 'ready' && (
            <ErrorBoundary><Routes>
              <Route path="/" element={<Home />} />
              <Route path="/login" element={<SignedOut><Login /></SignedOut>} />
              <Route path="/sign-up" element={<SignedOut><SignUp /></SignedOut>} />
              <Route path="/forgot-password" element={<ForgotPassword />} />
              <Route path="/reset-password" element={<ResetPassword />} />
              <Route path="/staff" element={<Only role="ADMIN"><ManageStaff /></Only>} />
              <Route path="/report" element={<Only role="CITIZEN"><ReportComplaint /></Only>} />
              <Route path="/complaints/:id" element={<SignedIn><ComplaintDetail /></SignedIn>} />
              <Route path="*" element={<NotFound />} />
            </Routes></ErrorBoundary>
          )}
        </main>
      </div>
    </AuthContext>
  )
}
