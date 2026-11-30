import { AnimatePresence, motion } from 'framer-motion'
import {
  BarChart3, Bot, CalendarClock, FileUp, LayoutDashboard, LogOut, MessageSquareText, Menu, PiggyBank, Plus,
  ReceiptText, Settings as SettingsIcon, Target, Users, Wallet, WifiOff, X,
} from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { useAuth } from '../../lib/auth'
import { useOnline } from '../../lib/online'
import { useData } from '../../lib/data'
import { Button, cx } from '../ui'
import TransactionForm from '../TransactionForm'
import { Logo } from './Logo'

export const NAV = [
  { to: '/', label: 'Command Center', short: 'Home', icon: LayoutDashboard },
  { to: '/transactions', label: 'Transactions', short: 'Activity', icon: ReceiptText },
  { to: '/social', label: 'Social Spending', short: 'Social', icon: Users },
  { to: '/people', label: 'People & Splits', short: 'People', icon: Wallet },
  { to: '/budgets', label: 'Budgets', short: 'Budgets', icon: PiggyBank },
  { to: '/goals', label: 'Goals', short: 'Goals', icon: Target },
  { to: '/recurring', label: 'Recurring', short: 'Recurring', icon: CalendarClock },
  { to: '/reports', label: 'Reports', short: 'Reports', icon: BarChart3 },
  { to: '/ingest', label: 'Auto-Capture', short: 'Capture', icon: MessageSquareText },
  { to: '/import', label: 'Import CSV', short: 'Import', icon: FileUp },
  { to: '/assistant', label: 'Assistant', short: 'Ask', icon: Bot },
  { to: '/settings', label: 'Settings', short: 'Settings', icon: SettingsIcon },
]
const MOBILE_PRIMARY = ['/', '/transactions', '/social', '/assistant']

function ThemeSwitch() {
  const { settings, updateSettings } = useAuth()
  const theme = settings?.theme ?? 'jarvis'
  return (
    <div className="flex rounded-xl border border-line/15 bg-bg/50 p-0.5 text-[11px] font-semibold tracking-wider" role="radiogroup" aria-label="Theme">
      {(['jarvis', 'spider'] as const).map((t) => (
        <button key={t} role="radio" aria-checked={theme === t} onClick={() => updateSettings({ theme: t })}
          className={cx('rounded-lg px-2.5 py-1 uppercase transition', theme === t ? (t === 'jarvis' ? 'bg-sky-500/20 text-sky-300' : 'bg-rose-500/20 text-rose-300') : 'text-faint hover:text-muted')}>
          {t}
        </button>
      ))}
    </div>
  )
}

export default function Shell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth()
  const online = useOnline()
  const { registerOpener, bump } = useData()
  const [txnOpen, setTxnOpen] = useState(false)
  const [preset, setPreset] = useState<Record<string, unknown> | undefined>()
  const [moreOpen, setMoreOpen] = useState(false)
  const loc = useLocation()

  useEffect(() => {
    registerOpener((p) => {
      setPreset(p)
      setTxnOpen(true)
    })
  }, [registerOpener])
  useEffect(() => { setMoreOpen(false) }, [loc.pathname])

  return (
    <div className="min-h-screen">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 flex-col border-r border-line/10 bg-surface/50 backdrop-blur-xl lg:flex">
        <div className="flex h-16 items-center px-5"><Logo /></div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-2" aria-label="Main">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === '/'}
              className={({ isActive }) => cx('group relative flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition',
                isActive ? 'bg-accent/10 text-ink' : 'text-muted hover:bg-raised/60 hover:text-ink')}>
              {({ isActive }) => (
                <>
                  {isActive && <motion.span layoutId="nav-indicator" className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r bg-accent shadow-glow" />}
                  <Icon className={cx('h-4 w-4', isActive ? 'text-accent' : 'text-faint group-hover:text-muted')} />
                  {label}
                </>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-line/10 p-3">
          <div className="flex items-center gap-3 rounded-xl px-2 py-2">
            <div className="grid h-8 w-8 place-items-center rounded-full bg-gradient-to-br from-accent/40 to-crimson/40 text-xs font-semibold">{user?.full_name?.[0] ?? 'S'}</div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm text-ink">{user?.full_name}</div>
              <div className="truncate text-[11px] text-faint">{user?.is_demo ? 'Demo account' : user?.email}</div>
            </div>
            <button onClick={logout} className="rounded-lg p-1.5 text-faint hover:bg-raised hover:text-ink" aria-label="Sign out" title="Sign out"><LogOut className="h-4 w-4" /></button>
          </div>
        </div>
      </aside>

      <div className="lg:pl-60">
        {!online && (
          <div role="status" className="flex items-center justify-center gap-2 border-b border-warn/20 bg-warn/10 px-4 py-1.5 text-center text-xs text-warn">
            <WifiOff className="h-3.5 w-3.5" /> You're offline. Changes can't be saved until the connection is back.
          </div>
        )}
        {user?.is_demo && (
          <div className="border-b border-warn/20 bg-warn/10 px-4 py-1.5 text-center text-xs text-warn">
            <strong className="font-semibold">DEMO DATA</strong> — fictional records in an isolated demo account. Create an account to track your real money.
          </div>
        )}
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line/10 bg-bg/70 px-4 backdrop-blur-xl sm:px-6">
          <div className="lg:hidden"><Logo compact /></div>
          <div className="hidden items-center gap-2 text-xs text-faint sm:flex lg:ml-0">
            <span className="h-1.5 w-1.5 animate-pulseDot rounded-full bg-good" /> Systems nominal
          </div>
          <div className="ml-auto flex items-center gap-2">
            <ThemeSwitch />
            <Button variant="primary" size="sm" icon={Plus} onClick={() => { setPreset(undefined); setTxnOpen(true) }} className="hidden sm:inline-flex">Add transaction</Button>
          </div>
        </header>
        <main className="mx-auto max-w-[1400px] px-4 pb-28 pt-6 sm:px-6 lg:pb-12">
          {/* Fade-in only. An exit animation (AnimatePresence mode="wait") would keep the outgoing
              wrapper mounted while `children` already renders the NEW route, mounting each page twice. */}
          <motion.div key={loc.pathname} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.18 }}>
            {children}
          </motion.div>
        </main>
      </div>

      {/* Mobile bottom nav */}
      <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-line/10 bg-surface/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl lg:hidden" aria-label="Mobile">
        <div className="grid grid-cols-5">
          {NAV.filter((n) => MOBILE_PRIMARY.includes(n.to)).slice(0, 2).map(({ to, short, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => cx('flex flex-col items-center gap-1 py-2.5 text-[10px]', isActive ? 'text-accent' : 'text-muted')}>
              <Icon className="h-5 w-5" />{short}
            </NavLink>
          ))}
          <button onClick={() => { setPreset(undefined); setTxnOpen(true) }} className="flex flex-col items-center justify-center" aria-label="Add transaction">
            <span className="grid h-11 w-11 place-items-center rounded-2xl bg-accent text-bg shadow-glow"><Plus className="h-5 w-5" /></span>
          </button>
          {NAV.filter((n) => MOBILE_PRIMARY.includes(n.to)).slice(2, 3).map(({ to, short, icon: Icon }) => (
            <NavLink key={to} to={to} className={({ isActive }) => cx('flex flex-col items-center gap-1 py-2.5 text-[10px]', isActive ? 'text-accent' : 'text-muted')}>
              <Icon className="h-5 w-5" />{short}
            </NavLink>
          ))}
          <button onClick={() => setMoreOpen(true)} className="flex flex-col items-center gap-1 py-2.5 text-[10px] text-muted"><Menu className="h-5 w-5" />More</button>
        </div>
      </nav>
      <AnimatePresence>
        {moreOpen && (
          <motion.div className="fixed inset-0 z-40 bg-black/70 backdrop-blur-sm lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setMoreOpen(false)}>
            <motion.div className="panel absolute inset-x-0 bottom-0 rounded-b-none p-4 pb-8" initial={{ y: 40 }} animate={{ y: 0 }} exit={{ y: 40 }} onClick={(e) => e.stopPropagation()}>
              <div className="mb-3 flex items-center justify-between"><span className="label">Navigate</span><button onClick={() => setMoreOpen(false)} aria-label="Close menu"><X className="h-5 w-5 text-muted" /></button></div>
              <div className="grid grid-cols-3 gap-2">
                {NAV.map(({ to, short, icon: Icon }) => (
                  <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => cx('flex flex-col items-center gap-1.5 rounded-xl border p-3 text-xs', isActive ? 'border-accent/40 bg-accent/10 text-accent' : 'border-line/10 text-muted')}>
                    <Icon className="h-5 w-5" />{short}
                  </NavLink>
                ))}
                <button onClick={logout} className="flex flex-col items-center gap-1.5 rounded-xl border border-line/10 p-3 text-xs text-muted"><LogOut className="h-5 w-5" />Sign out</button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      <TransactionForm open={txnOpen} preset={preset} onClose={() => setTxnOpen(false)} onSaved={() => { setTxnOpen(false); bump() }} />
    </div>
  )
}
