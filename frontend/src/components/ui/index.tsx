/**
 * SENTINEL design system primitives. Every screen is built from these so
 * spacing, radii, type and interaction states stay consistent.
 */
import { AnimatePresence, motion } from 'framer-motion'
import {
  AlertOctagon, AlertTriangle, ArrowLeftRight, Bus, Calendar, CircleDashed, Clapperboard, Coffee, Coins, Gauge,
  GraduationCap, Hand, HandCoins, HeartHandshake, HeartPulse, Home, Hourglass, Inbox, Info, Loader2, PieChart,
  PiggyBank, Repeat, ShieldCheck, ShoppingBag, ShoppingBasket, Sparkles, Tag, TrendingDown, TrendingUp, User,
  Users, UtensilsCrossed, Wallet, X, Zap, Headphones, Shield, Target, Laptop, Plane, Heart, Dumbbell, type LucideIcon,
} from 'lucide-react'
import { forwardRef, useEffect, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from 'react'

const ICONS: Record<string, LucideIcon> = {
  coffee: Coffee, utensils: UtensilsCrossed, 'shopping-basket': ShoppingBasket, bus: Bus, 'shopping-bag': ShoppingBag,
  clapperboard: Clapperboard, 'graduation-cap': GraduationCap, 'heart-pulse': HeartPulse, home: Home, repeat: Repeat,
  zap: Zap, users: Users, user: User, 'house-heart': Home, wallet: Wallet, 'arrow-left-right': ArrowLeftRight,
  'circle-dashed': CircleDashed, tag: Tag, sparkles: Sparkles, inbox: Inbox, hourglass: Hourglass, gauge: Gauge,
  'alert-octagon': AlertOctagon, 'shield-check': ShieldCheck, 'heart-handshake': HeartHandshake, 'trending-up': TrendingUp,
  'trending-down': TrendingDown, coins: Coins, calendar: Calendar, 'pie-chart': PieChart, 'hand-coins': HandCoins,
  hand: Hand, 'piggy-bank': PiggyBank, headphones: Headphones, shield: Shield, target: Target, laptop: Laptop,
  plane: Plane, heart: Heart, dumbbell: Dumbbell,
}
export function DynIcon({ name, className }: { name?: string | null; className?: string }) {
  const I = (name && ICONS[name]) || CircleDashed
  return <I className={className} aria-hidden />
}
export const ICON_CHOICES = Object.keys(ICONS)

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(' ')
}

// ------------------------------------------------------------------ Button
type BtnVariant = 'primary' | 'secondary' | 'ghost' | 'danger'
export const Button = forwardRef<HTMLButtonElement, ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: BtnVariant; size?: 'sm' | 'md'; loading?: boolean; icon?: LucideIcon
}>(function Button({ variant = 'secondary', size = 'md', loading, icon: Icon, className, children, disabled, ...rest }, ref) {
  const styles: Record<BtnVariant, string> = {
    primary: 'bg-accent text-bg hover:bg-accent/90 shadow-glow font-semibold',
    secondary: 'border border-line/20 bg-raised/60 text-ink hover:border-accent/40 hover:bg-raised',
    ghost: 'text-muted hover:text-ink hover:bg-raised/60',
    danger: 'border border-bad/30 bg-bad/10 text-bad hover:bg-bad/20',
  }
  return (
    <button ref={ref} disabled={disabled || loading}
      className={cx('inline-flex items-center justify-center gap-2 rounded-xl text-sm transition active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50',
        size === 'sm' ? 'h-8 px-3 text-xs' : 'h-10 px-4', styles[variant], className)} {...rest}>
      {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : Icon ? <Icon className="h-4 w-4" /> : null}
      {children}
    </button>
  )
})

// ------------------------------------------------------------------- Panel
export function Panel({ title, action, children, className, hud, subtitle, delay = 0 }: {
  title?: ReactNode; subtitle?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; hud?: boolean; delay?: number
}) {
  return (
    <motion.section initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, delay, ease: 'easeOut' }}
      className={cx('panel p-5', hud && 'panel-hud', className)}>
      {(title || action) && (
        <header className="mb-4 flex items-start justify-between gap-3">
          <div className="min-w-0">
            {title && <h2 className="text-[15px] font-semibold text-ink">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-muted">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </motion.section>
  )
}

// -------------------------------------------------------------------- Stat
export function Stat({ label, value, sub, tone = 'default', icon: Icon }: {
  label: string; value: ReactNode; sub?: ReactNode; tone?: 'default' | 'good' | 'bad' | 'accent' | 'warn'; icon?: LucideIcon
}) {
  const toneCls = { default: 'text-ink', good: 'text-good', bad: 'text-bad', accent: 'text-accent', warn: 'text-warn' }[tone]
  return (
    <div className="min-w-0">
      <div className="label flex items-center gap-1.5">{Icon && <Icon className="h-3.5 w-3.5" />}{label}</div>
      <div className={cx('num mt-1.5 truncate text-2xl font-semibold', toneCls)}>{value}</div>
      {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
    </div>
  )
}

// ------------------------------------------------------------------- Badge
export function Badge({ children, tone = 'default', className }: { children: ReactNode; tone?: 'default' | 'accent' | 'good' | 'warn' | 'bad' | 'crimson'; className?: string }) {
  const t = {
    default: 'border-line/15 bg-raised/60 text-muted',
    accent: 'border-accent/30 bg-accent/10 text-accent',
    good: 'border-good/30 bg-good/10 text-good',
    warn: 'border-warn/30 bg-warn/10 text-warn',
    bad: 'border-bad/30 bg-bad/10 text-bad',
    crimson: 'border-crimson/30 bg-crimson/10 text-crimson',
  }[tone]
  return <span className={cx('chip', t, className)}>{children}</span>
}

// ---------------------------------------------------------------- Progress
export function Progress({ value, tone, className, label }: { value: number; tone?: 'auto' | 'accent' | 'good' | 'warn' | 'bad'; className?: string; label?: string }) {
  const v = Math.max(0, Math.min(1, value))
  const t = tone && tone !== 'auto' ? tone : value >= 1 ? 'bad' : value >= 0.85 ? 'warn' : 'accent'
  const color = { accent: 'bg-accent', good: 'bg-good', warn: 'bg-warn', bad: 'bg-bad' }[t]
  return (
    <div className={cx('h-1.5 w-full overflow-hidden rounded-full bg-line/10', className)} role="progressbar" aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
      <motion.div className={cx('h-full rounded-full', color)} initial={{ width: 0 }} animate={{ width: `${v * 100}%` }} transition={{ duration: 0.8, ease: 'easeOut' }} />
    </div>
  )
}

// ------------------------------------------------------------- Form fields
export function Field({ label, hint, error, children, className }: { label: string; hint?: ReactNode; error?: string; children: ReactNode; className?: string }) {
  return (
    <label className={cx('block', className)}>
      <span className="mb-1.5 block text-xs font-medium text-muted">{label}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-[11px] text-faint">{hint}</span>}
      {error && <span className="mt-1 block text-[11px] text-bad">{error}</span>}
    </label>
  )
}
export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...p }, ref) {
  return <input ref={ref} className={cx('input', className)} {...p} />
})
export function Select({ className, children, ...p }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select className={cx('input appearance-none bg-[length:16px] pr-8', className)} {...p}>{children}</select>
}
export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}
      className={cx('relative h-6 w-11 shrink-0 rounded-full border transition', checked ? 'border-accent/50 bg-accent/30' : 'border-line/20 bg-raised')}>
      <span className={cx('absolute top-0.5 h-[18px] w-[18px] rounded-full transition-all', checked ? 'left-[22px] bg-accent' : 'left-0.5 bg-muted')} />
    </button>
  )
}

// ------------------------------------------------------------------- Modal
export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
    }
  }, [open, onClose])
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex items-end justify-center bg-black/70 p-0 backdrop-blur-sm sm:items-center sm:p-4"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
          <motion.div role="dialog" aria-modal="true" aria-label={title}
            initial={{ y: 24, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 24, opacity: 0 }} transition={{ duration: 0.22 }}
            className={cx('panel panel-hud max-h-[92vh] w-full overflow-y-auto rounded-b-none p-5 sm:rounded-2xl sm:p-6', wide ? 'sm:max-w-3xl' : 'sm:max-w-lg')}>
            <div className="mb-5 flex items-center justify-between">
              <h2 className="text-lg font-semibold">{title}</h2>
              <button onClick={onClose} aria-label="Close" className="rounded-lg p-1.5 text-muted hover:bg-raised hover:text-ink"><X className="h-4 w-4" /></button>
            </div>
            {children}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

// ------------------------------------------------------------ Empty/loading
export function EmptyState({ icon: Icon = Inbox, title, body, action }: { icon?: LucideIcon; title: string; body?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-10 text-center">
      <div className="mb-3 grid h-12 w-12 place-items-center rounded-2xl border border-line/15 bg-raised/60"><Icon className="h-5 w-5 text-accent" /></div>
      <p className="font-medium text-ink">{title}</p>
      {body && <p className="mt-1 max-w-sm text-sm text-muted">{body}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
export function Skeleton({ className }: { className?: string }) {
  return <div className={cx('relative overflow-hidden rounded-lg bg-raised/60', className)}><div className="absolute inset-0 -translate-x-full animate-scan bg-gradient-to-r from-transparent via-line/10 to-transparent" /></div>
}
export function ErrorNote({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-bad/30 bg-bad/10 px-4 py-3 text-sm text-bad">
      <AlertTriangle className="h-4 w-4 shrink-0" /> <span className="flex-1">{message}</span>
      {retry && <Button size="sm" variant="ghost" onClick={retry}>Retry</Button>}
    </div>
  )
}

// -------------------------------------------------------------------- Tabs
export function Tabs<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[] }) {
  return (
    <div className="inline-flex rounded-xl border border-line/15 bg-bg/50 p-1" role="tablist">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={value === o.value} onClick={() => onChange(o.value)}
          className={cx('relative rounded-lg px-3 py-1.5 text-xs font-medium transition', value === o.value ? 'text-ink' : 'text-muted hover:text-ink')}>
          {value === o.value && <motion.span layoutId={`tab-${options.map((x) => x.value).join()}`} className="absolute inset-0 rounded-lg bg-raised shadow-glow" transition={{ duration: 0.2 }} />}
          <span className="relative">{o.label}</span>
        </button>
      ))}
    </div>
  )
}

// ---------------------------------------------------------- Confirm button
export function ConfirmButton({ onConfirm, children, label = 'Confirm?', ...rest }: { onConfirm: () => void; children: ReactNode; label?: string } & Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'onClick'> & { variant?: BtnVariant; size?: 'sm' | 'md'; icon?: LucideIcon }) {
  const [armed, setArmed] = useState(false)
  useEffect(() => {
    if (!armed) return
    const t = setTimeout(() => setArmed(false), 3000)
    return () => clearTimeout(t)
  }, [armed])
  return (
    <Button {...rest} variant={armed ? 'danger' : rest.variant} onClick={() => (armed ? (setArmed(false), onConfirm()) : setArmed(true))}>
      {armed ? label : children}
    </Button>
  )
}

export function SeverityIcon({ severity, className }: { severity: string; className?: string }) {
  if (severity === 'critical') return <AlertOctagon className={cx('text-bad', className)} />
  if (severity === 'warning') return <AlertTriangle className={cx('text-warn', className)} />
  if (severity === 'positive') return <ShieldCheck className={cx('text-good', className)} />
  return <Info className={cx('text-accent', className)} />
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold sm:text-[28px]">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}
