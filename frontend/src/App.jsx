import { Suspense, lazy, useEffect, useState } from 'react'
import { BrowserRouter, Link, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import Brand from './components/Brand'
import ErrorBoundary from './components/ErrorBoundary'
import Layout from './components/Layout'
import { Button, Empty, Notice, PageHeader } from './components/ui'
import { errorMessage } from './api'
import { SessionProvider, useSession } from './hooks/useSession'
import { useAction } from './hooks/useAction'
import Login from './pages/Login'

const Dashboard = lazy(() => import('./pages/Dashboard'))
const Findings = lazy(() => import('./pages/Findings'))
const Devices = lazy(() => import('./pages/Devices'))
const DeviceDetail = lazy(() => import('./pages/DeviceDetail'))
const Scans = lazy(() => import('./pages/Scans'))
const ScanDetail = lazy(() => import('./pages/ScanDetail'))
const QuickScan = lazy(() => import('./pages/QuickScan'))
const Compliance = lazy(() => import('./pages/Compliance'))
const Reports = lazy(() => import('./pages/Reports'))
const Settings = lazy(() => import('./pages/Settings'))
const Activity = lazy(() => import('./pages/Activity'))
const TwoFactorRequired = lazy(() => import('./pages/TwoFactorRequired'))
const Billing = lazy(() => import('./pages/Billing'))
const Onboarding = lazy(() => import('./pages/Onboarding'))
const Register = lazy(() => import('./pages/Register'))
const ForgotPassword = lazy(() => import('./pages/ForgotPassword'))
const ResetPassword = lazy(() => import('./pages/ResetPassword'))
const VerifyEmail = lazy(() => import('./pages/VerifyEmail'))
const InviteAccept = lazy(() => import('./pages/InviteAccept'))

/** Full-page wait. Explains itself when the server needs time to wake up. */
function Waiting() {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 5000)
    return () => clearTimeout(timer)
  }, [])
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-4 px-4 text-center" role="status">
      <Brand />
      <p className="text-soft">{slow ? 'Waking up the server. This can take a minute after a quiet period.' : 'Loading'}</p>
    </div>
  )
}

function SignedInOnly() {
  const session = useSession()
  const location = useLocation()
  const leave = useAction(session.signOut)
  if (session.status === 'checking') return <Waiting />
  // After an expired session, signing in leads back to the same page. After signing out, the next person starts fresh.
  if (session.status === 'anonymous') return <Navigate to="/login" replace state={session.left ? null : { from: location }} />
  if (session.status === 'unreachable') {
    return (
      <div className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-5 px-4">
        <Brand />
        <Notice kind="error">{leave.error || errorMessage(session.error)}</Notice>
        <div className="flex gap-2"><Button onClick={session.retry}>Try again</Button><Button variant="quiet" busy={leave.busy} onClick={leave.run}>Sign out</Button></div>
      </div>
    )
  }
  if (session.user.must_set_up_two_factor) return <TwoFactorRequired />
  return <Outlet />
}

/** Managers only. The server refuses everyone else too. */
function ManagersOnly({ children }) {
  return useSession().canManage ? children : <NotFound />
}

/** Sign-in pages. Someone who is signed in goes on to the page they came for. */
function SignedOutOnly() {
  const { status } = useSession()
  const from = useLocation().state?.from
  if (status === 'checking') return <Waiting />
  if (status === 'ready' || status === 'unreachable') return <Navigate to={from ? `${from.pathname}${from.search}` : '/dashboard'} replace />
  return <Outlet />
}

function NotFound() {
  return (
    <>
      <PageHeader title="Page not found" />
      <Empty title="There is nothing at this address" action={<Link className="btn btn-primary" to="/dashboard">Go to overview</Link>}>The link may be old or mistyped.</Empty>
    </>
  )
}

export default function App() {
  return (
    <ErrorBoundary>
      <SessionProvider>
        <BrowserRouter>
          <Suspense fallback={<Waiting />}>
            <Routes>
              <Route element={<SignedOutOnly />}>
                <Route path="/login" element={<Login />} />
                <Route path="/register" element={<Register />} />
                <Route path="/forgot-password" element={<ForgotPassword />} />
              </Route>
              {/* Links from emails work whether or not someone is signed in */}
              <Route path="/reset-password/:token" element={<ResetPassword />} />
              <Route path="/verify-email/:token" element={<VerifyEmail />} />
              <Route path="/invite/:token" element={<InviteAccept />} />

              <Route element={<SignedInOnly />}>
                <Route element={<Layout />}>
                  <Route path="/dashboard" element={<Dashboard />} />
                  <Route path="/findings" element={<Findings />} />
                  <Route path="/devices" element={<Devices />} />
                  <Route path="/devices/:id" element={<DeviceDetail />} />
                  <Route path="/scans" element={<Scans />} />
                  <Route path="/scans/:id" element={<ScanDetail />} />
                  <Route path="/quick-scan" element={<QuickScan />} />
                  <Route path="/compliance" element={<Compliance />} />
                  <Route path="/reports" element={<Reports />} />
                  <Route path="/settings" element={<Settings />} />
                  <Route path="/activity" element={<ManagersOnly><Activity /></ManagersOnly>} />
                  <Route path="/billing" element={<Billing />} />
                  <Route path="/onboarding" element={<Onboarding />} />
                  {/* Pages that were merged into others */}
                  <Route path="/operations" element={<Navigate to="/findings" replace />} />
                  <Route path="/risk" element={<Navigate to="/devices" replace />} />
                  <Route path="/" element={<Navigate to="/dashboard" replace />} />
                  <Route path="*" element={<NotFound />} />
                </Route>
              </Route>
            </Routes>
          </Suspense>
        </BrowserRouter>
      </SessionProvider>
    </ErrorBoundary>
  )
}
