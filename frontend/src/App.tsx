import { Building2, Info, LogOut, Plus } from 'lucide-react'
import { lazy, type ReactNode, Suspense, useEffect, useState } from 'react'
import { Link, Navigate, NavLink, Route, Routes, useLocation } from 'react-router'

import { api, type Role, type User } from './api'
import { AuthContext, useAuth } from './auth'
import logo from './logo.svg'
import { ForgotPassword, Login, ResetPassword, SignUp } from './pages/AccountPages'
import ComplaintDetail from './pages/ComplaintDetail'
import ComplaintList from './pages/ComplaintList'
import ManageStaff from './pages/ManageStaff'
import ReportComplaint from './pages/ReportComplaint'
import { ErrorMessage, Loading } from './ui'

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

function Home() {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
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
      {user.role === 'ADMIN' && <Suspense fallback={<Loading />}><Dashboard /></Suspense>}
      <ComplaintList />
    </div>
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
  const [user, setUser] = useState<User | null>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')

  const { pathname } = useLocation()

  // A new page starts at the top, not where the last one was left.
  useEffect(() => { document.documentElement.scrollTop = 0 }, [pathname])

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
      <div className="min-h-screen">
        <Header />
        <main key={pathname} className="mx-auto max-w-6xl animate-rise px-4 py-6 sm:py-10">
          {state === 'loading' && <Loading />}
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
              <Route path="*" element={<p className="card p-8 text-center">Page not found. <Link className="link" to="/">Go to the start</Link></p>} />
            </Routes>
          )}
        </main>
      </div>
    </AuthContext>
  )
}
