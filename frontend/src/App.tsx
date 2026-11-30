import { lazy, Suspense, useEffect, useRef } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import ErrorBoundary from './components/ErrorBoundary'
import Shell from './components/layout/Shell'
import { Skeleton } from './components/ui'
import { useAuth } from './lib/auth'
import { useOnline } from './lib/online'
import { WifiOff } from 'lucide-react'
import AuthPage from './pages/Auth'
import Dashboard from './pages/Dashboard'
import Onboarding from './pages/Onboarding'

// Secondary screens are code-split so the first paint stays small.
const Transactions = lazy(() => import('./pages/Transactions'))
const Social = lazy(() => import('./pages/Social'))
const People = lazy(() => import('./pages/People'))
const Budgets = lazy(() => import('./pages/Budgets'))
const Goals = lazy(() => import('./pages/Goals'))
const Recurring = lazy(() => import('./pages/Recurring'))
const Reports = lazy(() => import('./pages/Reports'))
const Ingest = lazy(() => import('./pages/Ingest'))
const ImportCsv = lazy(() => import('./pages/ImportCsv'))
const Assistant = lazy(() => import('./pages/Assistant'))
const SettingsPage = lazy(() => import('./pages/Settings'))

function Loading() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-8 w-56" />
      <div className="grid gap-4 md:grid-cols-3"><Skeleton className="h-32" /><Skeleton className="h-32" /><Skeleton className="h-32" /></div>
      <Skeleton className="h-72" />
    </div>
  )
}

export default function App() {
  const { user, ready, settings } = useAuth()
  const { pathname } = useLocation()
  const online = useOnline()
  // The offline screen promises to open by itself: reload once the connection returns.
  const wasOffline = useRef(false)
  useEffect(() => {
    if (!user && !online) wasOffline.current = true
    else if (wasOffline.current && online && !user) window.location.reload()
  }, [online, user])
  if (!ready) {
    return (
      <div className="grid min-h-screen place-items-center">
        <div className="flex flex-col items-center gap-3 text-sm text-muted">
          <div className="h-10 w-10 animate-spin rounded-full border-2 border-accent/20 border-t-accent" />
          Initialising SENTINEL…
        </div>
      </div>
    )
  }
  // Opened without internet and no session restored: say so, instead of showing a login
  // form that can't work. Reloads automatically when the connection returns.
  if (!user && !online) {
    return (
      <div className="grid min-h-screen place-items-center p-6 text-center">
        <div className="max-w-xs space-y-3">
          <WifiOff className="mx-auto h-10 w-10 text-warn" />
          <h1 className="font-display text-xl font-semibold text-ink">You're offline</h1>
          <p className="text-sm text-muted">SENTINEL needs internet to load your money. It will open by itself when you're back online.</p>
          <button className="rounded-xl border border-line/20 px-4 py-2 text-sm text-ink" onClick={() => window.location.reload()}>Try again</button>
        </div>
      </div>
    )
  }
  if (!user) {
    return (
      <Routes>
        <Route path="/register" element={<AuthPage mode="register" />} />
        <Route path="/forgot-password" element={<AuthPage mode="forgot" />} />
        <Route path="/reset-password" element={<AuthPage mode="reset" />} />
        <Route path="*" element={<AuthPage mode="login" />} />
      </Routes>
    )
  }
  if (settings && !settings.onboarded) return <Onboarding />
  return (
    <Shell>
      <ErrorBoundary resetKey={pathname}>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/transactions" element={<Transactions />} />
          <Route path="/social" element={<Social />} />
          <Route path="/people" element={<People />} />
          <Route path="/people/:id" element={<People />} />
          <Route path="/budgets" element={<Budgets />} />
          <Route path="/goals" element={<Goals />} />
          <Route path="/recurring" element={<Recurring />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/ingest" element={<Ingest />} />
          <Route path="/import" element={<ImportCsv />} />
          <Route path="/assistant" element={<Assistant />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/register" element={<Navigate to="/" replace />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
      </ErrorBoundary>
    </Shell>
  )
}
