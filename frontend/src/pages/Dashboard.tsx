import { motion } from 'framer-motion'
import { AlertTriangle, ArrowRight, CalendarClock, CalendarDays, Coins, Landmark, PiggyBank, Radar, TrendingDown, TrendingUp, Wallet } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CategoryList, IncomeVsExpense, SimpleBars, SpendTrend, SplitDonut } from '../components/charts'
import TransactionForm from '../components/TransactionForm'
import TxnRow from '../components/TxnRow'
import { Badge, Button, cx, DynIcon, EmptyState, ErrorNote, Panel, Progress, SeverityIcon, Skeleton, Stat } from '../components/ui'
import { useData } from '../lib/data'
import { money, pct, shortDate, toNum } from '../lib/format'
import { useApi } from '../lib/hooks'
import type { Dashboard as D, Transaction } from '../lib/types'

const PACE: Record<string, { label: string; tone: 'good' | 'warn' | 'bad' | 'accent' | 'default' }> = {
  on_track: { label: 'On track', tone: 'good' },
  ahead_of_pace: { label: 'Spending fast', tone: 'warn' },
  over_budget: { label: 'Over budget', tone: 'bad' },
  no_budget: { label: 'No budget set', tone: 'default' },
  period_over: { label: 'Period ended', tone: 'default' },
}

function SafeToSpendHero({ d }: { d: D }) {
  const s = d.safe_to_spend
  const util = s.budget_utilization ?? 0
  const pace = PACE[s.pace_status] ?? PACE.on_track
  const R = 62
  const C = 2 * Math.PI * R
  return (
    <Panel hud className="overflow-hidden lg:col-span-2" delay={0}>
      <div className="absolute -right-24 -top-24 h-64 w-64 rounded-full bg-accent/10 blur-3xl" aria-hidden />
      <div className="relative flex flex-col gap-6 md:flex-row md:items-center">
        <div className="relative mx-auto h-40 w-40 shrink-0 md:mx-0">
          <svg viewBox="0 0 160 160" className="h-full w-full -rotate-90">
            <circle cx="80" cy="80" r={R} fill="none" stroke="rgb(var(--line) / 0.1)" strokeWidth="10" />
            <motion.circle cx="80" cy="80" r={R} fill="none" strokeWidth="10" strokeLinecap="round"
              stroke={util >= 1 ? 'rgb(var(--bad))' : util > 0.85 ? 'rgb(var(--warn))' : 'rgb(var(--accent))'}
              strokeDasharray={C} initial={{ strokeDashoffset: C }} animate={{ strokeDashoffset: C * (1 - Math.min(util, 1)) }} transition={{ duration: 1.1, ease: 'easeOut' }} />
            <circle cx="80" cy="80" r="48" fill="none" stroke="rgb(var(--crimson) / 0.25)" strokeWidth="1" strokeDasharray="2 5" />
          </svg>
          <div className="absolute inset-0 grid place-items-center text-center">
            <div>
              <div className="num text-2xl font-semibold">{s.budget_utilization !== null ? pct(util) : '—'}</div>
              <div className="text-[10px] uppercase tracking-widest text-muted">budget used</div>
            </div>
          </div>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="label">Safe to spend today</span>
            <Badge tone={pace.tone === 'default' ? 'default' : pace.tone}>{pace.label}</Badge>
          </div>
          <div className="num mt-2 text-5xl font-semibold text-ink sm:text-6xl">{money(s.daily_allowance)}</div>
          <p className="mt-2 text-sm text-muted">
            {s.days_remaining > 1 && <><span className="text-ink">{money(s.weekly_allowance)}</span> for the next {Math.min(7, s.days_remaining)} days · </>}
            {s.days_remaining === 1 ? <>Last day of this budget period ({shortDate(s.period_end)})</> : <><span className="text-ink">{s.days_remaining}</span> days left until {shortDate(s.period_end)}</>}
          </p>
          <div className="mt-5 grid grid-cols-2 gap-4 border-t border-line/10 pt-4 sm:grid-cols-4">
            <Stat label="Available" value={money(s.available)} tone={toNum(s.available) < 0 ? 'bad' : 'default'} sub="after reserves" />
            <Stat label="Budget left" value={s.budget_remaining !== null ? money(s.budget_remaining) : '—'} tone={toNum(s.budget_remaining) < 0 ? 'bad' : 'default'} sub={s.effective_budget ? `of ${money(s.effective_budget)}` : 'no budget'} />
            <Stat label="Reserved" value={money(toNum(s.reserved_commitments) + toNum(s.emergency_reserve) + toNum(s.earmarked_goals))} sub="bills · reserve · goals" />
            <Stat label="Projected end" value={money(s.projected_end_balance)} tone={toNum(s.projected_end_balance) < 0 ? 'bad' : 'default'} sub="at current pace" />
          </div>
        </div>
      </div>
    </Panel>
  )
}

export default function Dashboard() {
  const { version, openNewTxn, bump } = useData()
  const { data: d, error, loading, reload } = useApi<D>('/dashboard', [version])
  const [editing, setEditing] = useState<Transaction | null>(null)

  if (error) return <ErrorNote message={error} retry={reload} />
  if (!d || (loading && !d)) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <div className="grid gap-4 lg:grid-cols-3"><Skeleton className="h-64 lg:col-span-2" /><Skeleton className="h-64" /></div>
        <div className="grid gap-4 md:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>
      </div>
    )
  }
  const p = d.period
  const empty = d.recent_transactions.length === 0
  const greeting = new Date().getHours() < 12 ? 'Good morning' : new Date().getHours() < 18 ? 'Good afternoon' : 'Good evening'

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="label flex items-center gap-2"><Radar className="h-3.5 w-3.5 text-accent" /> Command Center</div>
          <h1 className="mt-1 text-2xl font-semibold sm:text-3xl">{greeting}.</h1>
          <p className="text-sm text-muted">Budget period {shortDate(d.safe_to_spend.period_start)} – {shortDate(d.safe_to_spend.period_end)} · day {d.safe_to_spend.days_elapsed} of {d.safe_to_spend.days_total}</p>
        </div>
      </div>

      {d.alerts.length > 0 && (
        <div className="space-y-2">
          {d.alerts.map((a) => (
            <motion.div key={a.id} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }}
              className={cx('flex items-center gap-3 rounded-xl border px-4 py-2.5 text-sm', a.severity === 'critical' ? 'border-bad/30 bg-bad/10' : a.severity === 'warning' ? 'border-warn/30 bg-warn/10' : 'border-accent/20 bg-accent/5')}>
              <SeverityIcon severity={a.severity} className="h-4 w-4 shrink-0" /><span className="text-ink">{a.message}</span>
            </motion.div>
          ))}
        </div>
      )}

      {empty && (
        <Panel hud>
          <EmptyState icon={Wallet} title="Your command centre is ready" body="Add your first transaction, paste a bank SMS, or import a CSV statement. Every number here is computed from your own records."
            action={<div className="flex flex-wrap justify-center gap-2"><Button variant="primary" onClick={() => openNewTxn()}>Add transaction</Button><Link to="/ingest"><Button>Paste bank SMS</Button></Link><Link to="/import"><Button>Import CSV</Button></Link></div>} />
        </Panel>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <SafeToSpendHero d={d} />
        <Panel title="Where it went" subtitle="Personal vs spending on others" delay={0.05}>
          <div className="flex items-center gap-5">
            <SplitDonut a={toNum(d.social.personal)} b={toNum(d.social.social)} size={132} />
            <div className="space-y-3 text-sm">
              <div><div className="flex items-center gap-2 text-muted"><span className="h-2 w-2 rounded-full" style={{ background: 'var(--series-1)' }} />Personal</div><div className="num text-lg font-semibold">{money(d.social.personal)}</div></div>
              <div><div className="flex items-center gap-2 text-muted"><span className="h-2 w-2 rounded-full" style={{ background: 'var(--series-2)' }} />On others</div><div className="num text-lg font-semibold">{money(d.social.social)}</div></div>
            </div>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-line/10 pt-3 text-xs">
            <div><div className="text-muted">Owed to you</div><div className="num text-base font-semibold text-good">{money(d.social.owed_to_me)}</div></div>
            <div><div className="text-muted">You owe</div><div className="num text-base font-semibold text-ink">{money(d.social.i_owe)}</div></div>
          </div>
          <Link to="/social" className="mt-3 inline-flex items-center gap-1 text-xs text-accent hover:underline">Social breakdown <ArrowRight className="h-3 w-3" /></Link>
        </Panel>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        {[
          { label: 'Total balance', value: money(d.total_balance), icon: Landmark, sub: `${d.accounts.length} account${d.accounts.length === 1 ? '' : 's'}`, tone: toNum(d.total_balance) < 0 ? 'bad' : 'default' },
          { label: 'Income this period', value: money(p.income), icon: TrendingUp, sub: toNum(d.expected_monthly_income) ? `expected ${money(d.expected_monthly_income)}` : 'actual credits', tone: 'good' },
          { label: 'Spent this period', value: money(p.net_spending), icon: TrendingDown, sub: toNum(p.refunds) ? `after ${money(p.refunds)} refunds` : `${p.expense_count} expenses` },
          { label: 'Savings', value: money(p.savings), icon: PiggyBank, sub: p.savings_rate !== null ? `${pct(p.savings_rate)} of income` : 'no income yet', tone: toNum(p.savings) < 0 ? 'bad' : 'accent' },
          { label: 'Avg per day', value: money(toNum(p.avg_daily_spend).toFixed(0)), icon: CalendarDays, sub: `burn rate ${money(toNum(d.safe_to_spend.daily_burn_rate).toFixed(0))}/day` },
        ].map((s, i) => (
          <Panel key={s.label} className={cx('p-4', i === 4 && 'col-span-2 lg:col-span-1')} delay={0.05 + i * 0.03}>
            <Stat label={s.label} value={s.value} icon={s.icon} sub={s.sub} tone={s.tone as any} />
          </Panel>
        ))}
      </div>

      {d.safe_to_spend.effective_budget && (
        <Panel className="p-4" delay={0.1}>
          <div className="mb-2 flex items-center justify-between text-sm">
            <span className="text-muted">Monthly spending progress</span>
            <span className="num"><span className="font-semibold text-ink">{money(d.safe_to_spend.spent_this_period)}</span> <span className="text-muted">/ {money(d.safe_to_spend.effective_budget)}</span></span>
          </div>
          <div className="relative">
            <Progress value={d.safe_to_spend.budget_utilization ?? 0} label="Budget used" />
            {d.safe_to_spend.days_total > 0 && (
              <div className="absolute -top-1 h-3.5 w-px bg-ink/60" style={{ left: `${(d.safe_to_spend.days_elapsed / d.safe_to_spend.days_total) * 100}%` }} title="Where you'd be at an even pace" />
            )}
          </div>
          <div className="mt-1.5 text-[11px] text-faint">Marker shows an even spending pace for today ({money(d.safe_to_spend.expected_spend_by_now)}).</div>
        </Panel>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <Panel title="Daily spending" subtitle="This budget period" className="lg:col-span-2" delay={0.12}>
          <SpendTrend data={d.daily_trend} height={220} />
        </Panel>
        <Panel title="Top categories" subtitle="Net of refunds" delay={0.14} action={<Link to="/reports" className="text-xs text-accent hover:underline">Reports</Link>}>
          {d.categories.length ? <CategoryList data={d.categories} limit={5} /> : <EmptyState title="No spending yet" />}
        </Panel>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Panel title="Income vs expenditure" subtitle="Last 6 budget months" delay={0.16}><IncomeVsExpense data={d.income_vs_expense} /></Panel>
        <Panel title="Weekly trend" subtitle="Last 8 weeks" delay={0.18}><SimpleBars data={d.weekly_trend.map((w) => ({ label: shortDate(w.bucket), value: w.spending }))} height={220} /></Panel>
        <Panel title="Upcoming payments" subtitle="Confirmed recurring, next 30 days" delay={0.2} action={<Link to="/recurring" className="text-xs text-accent hover:underline">Manage</Link>}>
          {d.upcoming.length ? (
            <ul className="space-y-2">
              {d.upcoming.slice(0, 6).map((u) => (
                <li key={u.id + u.due_date} className="flex items-center gap-3 rounded-xl border border-line/10 px-3 py-2">
                  <CalendarClock className={cx('h-4 w-4', u.direction === 'credit' ? 'text-good' : 'text-accent')} />
                  <div className="min-w-0 flex-1"><div className="truncate text-sm">{u.name}</div><div className="text-[11px] text-muted">{shortDate(u.due_date)} · {u.kind}</div></div>
                  <div className={cx('num text-sm font-semibold', u.direction === 'credit' && 'text-good')}>{u.direction === 'credit' ? '+' : ''}{money(u.amount)}</div>
                </li>
              ))}
            </ul>
          ) : <EmptyState icon={CalendarClock} title="Nothing scheduled" body="Confirm detected recurring payments to see them here." />}
        </Panel>
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <Panel title="Intelligence" subtitle="Generated from your transactions" className="lg:col-span-2" delay={0.22} hud>
          <ul className="space-y-2.5">
            {d.insights.map((i) => (
              <li key={i.id} className="flex gap-3 rounded-xl border border-line/10 bg-bg/30 p-3">
                <div className={cx('grid h-8 w-8 shrink-0 place-items-center rounded-lg', i.severity === 'critical' ? 'bg-bad/15 text-bad' : i.severity === 'warning' ? 'bg-warn/15 text-warn' : i.severity === 'positive' ? 'bg-good/15 text-good' : 'bg-accent/10 text-accent')}>
                  <DynIcon name={i.icon} className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-sm font-medium">{i.title}{i.metric && <span className="num text-xs text-muted">{i.metric}</span>}</div>
                  <p className="mt-0.5 text-xs leading-relaxed text-muted">{i.message}</p>
                </div>
              </li>
            ))}
          </ul>
        </Panel>
        <Panel title="Recent transactions" className="lg:col-span-3" delay={0.24} action={<Link to="/transactions" className="text-xs text-accent hover:underline">View all</Link>}>
          {d.recent_transactions.length ? (
            <div className="-mx-2">{d.recent_transactions.map((t) => <TxnRow key={t.id} t={t} onClick={() => setEditing(t)} />)}</div>
          ) : <EmptyState icon={Coins} title="No transactions yet" />}
          {d.accounts.some((a) => a.reported_balance && Math.abs(toNum(a.reported_balance) - toNum(a.balance)) > 1) && (
            <p className="mt-3 flex items-center gap-2 text-[11px] text-warn"><AlertTriangle className="h-3.5 w-3.5" />A bank-reported balance differs from SENTINEL's computed balance — check for missing transactions.</p>
          )}
        </Panel>
      </div>
      <TransactionForm open={!!editing} txn={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); bump() }} />
    </div>
  )
}
