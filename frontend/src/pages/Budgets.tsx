import { CalendarCheck, Check, Plus, Trash2, Wallet } from 'lucide-react'
import { useState } from 'react'
import { Badge, Button, ConfirmButton, cx, EmptyState, ErrorNote, Field, Input, Modal, PageHeader, Panel, Progress, Select, Skeleton, Stat, Toggle } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/data'
import { money, shortDate, toNum } from '../lib/format'
import { useApi } from '../lib/hooks'
import { useToast } from '../lib/toast'
import type { Budget, Category, SafeToSpend } from '../lib/types'

const STATUS: Record<string, { label: string; tone: 'good' | 'warn' | 'bad' | 'default' }> = {
  on_track: { label: 'On track', tone: 'good' }, ahead_of_pace: { label: 'Ahead of pace', tone: 'warn' },
  critical: { label: '90%+ used', tone: 'warn' }, exceeded: { label: 'Exceeded', tone: 'bad' }, invalid: { label: 'Invalid', tone: 'default' },
}

function BudgetModal({ open, onClose, onSaved, budget }: { open: boolean; onClose: () => void; onSaved: () => void; budget?: Budget | null }) {
  const { data: cats } = useApi<Category[]>('/categories')
  const toast = useToast()
  const [f, setF] = useState<Record<string, any>>({})
  const [err, setErr] = useState<string | null>(null)
  const v = (k: string, d: any = '') => f[k] ?? (budget as any)?.[k] ?? d
  async function save(e: React.FormEvent) {
    e.preventDefault(); setErr(null)
    try {
      if (budget) await api(`/budgets/${budget.id}`, { method: 'PATCH', body: { name: v('name'), amount: v('amount'), rollover: v('rollover', false) } })
      else await api('/budgets', { body: { name: v('name'), amount: v('amount'), period_type: v('period_type', 'monthly'), category_id: v('category_id') || null, rollover: v('rollover', false), start_date: v('start_date') || null, end_date: v('end_date') || null } })
      toast('Budget saved'); setF({}); onSaved()
    } catch (e) { setErr((e as Error).message) }
  }
  return (
    <Modal open={open} onClose={onClose} title={budget ? `Edit ${budget.name}` : 'New budget'}>
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <Field label="Name" className="sm:col-span-2"><Input required value={v('name')} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Eating out" /></Field>
        <Field label="Amount"><Input required inputMode="decimal" value={v('amount')} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field>
        {!budget && <Field label="Period"><Select value={v('period_type', 'monthly')} onChange={(e) => setF({ ...f, period_type: e.target.value })}><option value="monthly">Monthly</option><option value="weekly">Weekly</option><option value="custom">Custom dates</option></Select></Field>}
        {!budget && <Field label="Category" hint="Empty = overall budget" className="sm:col-span-2"><Select value={v('category_id')} onChange={(e) => setF({ ...f, category_id: e.target.value })}><option value="">All spending (overall)</option>{cats?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>}
        {!budget && v('period_type') === 'custom' && <><Field label="Start"><Input type="date" required value={v('start_date')} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></Field><Field label="End"><Input type="date" required value={v('end_date')} onChange={(e) => setF({ ...f, end_date: e.target.value })} /></Field></>}
        <div className="flex items-center justify-between rounded-xl border border-line/10 p-3 sm:col-span-2">
          <div><div className="text-sm">Roll over unspent money</div><div className="text-xs text-muted">Last period's leftover (or overspend) carries into this one</div></div>
          <Toggle label="Rollover" checked={!!v('rollover', false)} onChange={(x) => setF({ ...f, rollover: x })} />
        </div>
        {err && <p className="text-sm text-bad sm:col-span-2">{err}</p>}
        <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary">Save budget</Button></div>
      </form>
    </Modal>
  )
}

export default function Budgets() {
  const { version, bump } = useData()
  const toast = useToast()
  const { data: budgets, error, reload } = useApi<Budget[]>('/budgets', [version])
  const { data: sts } = useApi<SafeToSpend>('/safe-to-spend', [version])
  const [modal, setModal] = useState<{ open: boolean; budget?: Budget | null }>({ open: false })
  const [alloc, setAlloc] = useState({ name: '', amount: '', due_date: '' })

  const overall = budgets?.find((b) => !b.category_id && b.is_active)
  const others = budgets?.filter((b) => b !== overall) ?? []
  const act = async (fn: () => Promise<unknown>, msg: string) => { try { await fn(); toast(msg); bump() } catch (e) { toast((e as Error).message, 'error') } }

  return (
    <div>
      <PageHeader title="Budgets" subtitle="Plan the month; SENTINEL keeps you on pace" actions={<Button variant="primary" icon={Plus} onClick={() => setModal({ open: true })}>New budget</Button>} />
      {error && <ErrorNote message={error} retry={reload} />}
      {!budgets ? <Skeleton className="h-64" /> : (
        <div className="space-y-4">
          {sts && (
            <Panel hud title="Safe-to-spend engine" subtitle={`${shortDate(sts.period_start)} – ${shortDate(sts.period_end)} · ${sts.days_remaining} days left`}>
              <div className="grid gap-5 lg:grid-cols-[1.3fr_1fr]">
                <div className="space-y-2 text-sm">
                  {[
                    ['Current funds (all accounts)', sts.current_funds, ''],
                    ['− Upcoming bills & planned expenses', sts.reserved_commitments, 'text-muted'],
                    ['− Emergency reserve', sts.emergency_reserve, 'text-muted'],
                    ['− Money set aside for goals', sts.earmarked_goals, 'text-muted'],
                  ].map(([l, v, c]) => <div key={l} className={cx('flex justify-between', c)}><span>{l}</span><span className="num">{money(v)}</span></div>)}
                  <div className="flex justify-between border-t border-line/10 pt-2 font-semibold"><span>= Available money</span><span className={cx('num', toNum(sts.available) < 0 && 'text-bad')}>{money(sts.available)}</span></div>
                  <div className="flex justify-between text-muted"><span>÷ {sts.days_remaining} remaining days</span><span className="num">{money(sts.daily_allowance_cash)}/day</span></div>
                  {sts.daily_allowance_budget !== null && <div className="flex justify-between text-muted"><span>Budget left ÷ days</span><span className="num">{money(sts.daily_allowance_budget)}/day</span></div>}
                  <div className="flex justify-between rounded-xl bg-accent/10 px-3 py-2 font-semibold text-accent"><span>Safe daily allowance (lower of the two)</span><span className="num">{money(sts.daily_allowance)}</span></div>
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <Stat label="Next 7 days" value={money(sts.weekly_allowance)} sub="daily allowance × days, capped at period end" />
                  <Stat label="Burn rate" value={`${money(toNum(sts.daily_burn_rate).toFixed(0))}/day`} />
                  <Stat label="Projected spend" value={money(sts.projected_period_spend)} tone={sts.effective_budget && toNum(sts.projected_period_spend) > toNum(sts.effective_budget) ? 'warn' : 'default'} />
                  <Stat label="Projected end balance" value={money(sts.projected_end_balance)} tone={toNum(sts.projected_end_balance) < 0 ? 'bad' : 'default'} />
                </div>
              </div>
            </Panel>
          )}

          {overall ? (
            <Panel title={overall.name} subtitle={`Overall ${overall.period_type} budget${overall.rollover ? ' · rollover on' : ''}`}
              action={<div className="flex gap-1"><Button size="sm" variant="ghost" onClick={() => setModal({ open: true, budget: overall })}>Edit</Button><ConfirmButton size="sm" variant="ghost" icon={Trash2} onConfirm={() => act(() => api(`/budgets/${overall.id}`, { method: 'DELETE' }), 'Budget deleted')}>{''}</ConfirmButton></div>}>
              <div className="flex items-end justify-between"><div className="num text-3xl font-semibold">{money(overall.spent)}<span className="text-base text-muted"> / {money(toNum(overall.amount) + toNum(overall.carried_over))}</span></div><Badge tone={STATUS[overall.status ?? 'on_track']?.tone}>{STATUS[overall.status ?? 'on_track']?.label}</Badge></div>
              <Progress value={overall.utilization ?? 0} className="mt-3" label="Overall budget" />
              {toNum(overall.carried_over) !== 0 && <p className="mt-2 text-xs text-muted">Includes {money(overall.carried_over)} carried over from last period.</p>}
              <div className="mt-5 border-t border-line/10 pt-4">
                <div className="label mb-2 flex items-center gap-2"><CalendarCheck className="h-3.5 w-3.5" />Planned expenses (reserved from safe-to-spend)</div>
                <ul className="space-y-1.5">
                  {overall.allocations.map((a) => (
                    <li key={a.id} className="flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-raised/40">
                      <button aria-label={a.is_done ? 'Mark not done' : 'Mark done'} onClick={() => act(() => api(`/allocations/${a.id}`, { method: 'PATCH', body: { is_done: !a.is_done } }), a.is_done ? 'Reopened' : 'Marked as done')}
                        className={cx('grid h-5 w-5 place-items-center rounded border', a.is_done ? 'border-good bg-good/20 text-good' : 'border-line/30')}>{a.is_done && <Check className="h-3 w-3" />}</button>
                      <span className={cx('flex-1 text-sm', a.is_done && 'text-faint line-through')}>{a.name}{a.due_date && <span className="ml-2 text-xs text-muted">due {shortDate(a.due_date)}</span>}</span>
                      <span className="num text-sm">{money(a.amount)}</span>
                      <button aria-label="Delete planned expense" onClick={() => act(() => api(`/allocations/${a.id}`, { method: 'DELETE' }), 'Removed')} className="text-faint hover:text-bad"><Trash2 className="h-3.5 w-3.5" /></button>
                    </li>
                  ))}
                </ul>
                <form className="mt-2 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); act(() => api(`/budgets/${overall.id}/allocations`, { body: { ...alloc, due_date: alloc.due_date || null } }), 'Planned expense added').then(() => setAlloc({ name: '', amount: '', due_date: '' })) }}>
                  <Input required placeholder="Planned expense" className="h-9 min-w-[140px] flex-1" value={alloc.name} onChange={(e) => setAlloc({ ...alloc, name: e.target.value })} />
                  <Input required placeholder="Amount" inputMode="decimal" className="h-9 w-28" value={alloc.amount} onChange={(e) => setAlloc({ ...alloc, amount: e.target.value })} />
                  <Input type="date" aria-label="Due date" className="h-9 w-40" value={alloc.due_date} onChange={(e) => setAlloc({ ...alloc, due_date: e.target.value })} />
                  <Button size="sm" className="h-9" icon={Plus}>Add</Button>
                </form>
              </div>
            </Panel>
          ) : (
            <Panel><EmptyState icon={Wallet} title="No overall budget" body="Set a monthly budget so SENTINEL can pace your spending." action={<Button variant="primary" onClick={() => setModal({ open: true })}>Create budget</Button>} /></Panel>
          )}

          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {others.map((b) => {
              const st = STATUS[b.status ?? 'on_track'] ?? STATUS.on_track
              return (
                <Panel key={b.id} className={cx('p-4', !b.is_active && 'opacity-50')}>
                  <div className="flex items-start justify-between gap-2">
                    <div><div className="font-medium">{b.name}</div><div className="text-xs text-muted">{b.category?.name ?? 'Overall'} · {b.period_type}{b.period_start && ` · ${shortDate(b.period_start)}–${shortDate(b.period_end!)}`}</div></div>
                    <Badge tone={st.tone}>{st.label}</Badge>
                  </div>
                  <div className="num mt-3 text-xl font-semibold">{money(b.spent)} <span className="text-sm text-muted">/ {money(b.amount)}</span></div>
                  <Progress value={b.utilization ?? 0} className="mt-2" label={b.name} />
                  <div className="mt-2 flex items-center justify-between text-xs text-muted">
                    <span>{toNum(b.remaining) >= 0 ? `${money(b.remaining)} left` : `${money(-toNum(b.remaining))} over`}</span>
                    <div className="flex gap-1">
                      <Button size="sm" variant="ghost" onClick={() => setModal({ open: true, budget: b })}>Edit</Button>
                      <Button size="sm" variant="ghost" onClick={() => act(() => api(`/budgets/${b.id}`, { method: 'PATCH', body: { is_active: !b.is_active } }), b.is_active ? 'Paused' : 'Resumed')}>{b.is_active ? 'Pause' : 'Resume'}</Button>
                      <ConfirmButton size="sm" variant="ghost" icon={Trash2} onConfirm={() => act(() => api(`/budgets/${b.id}`, { method: 'DELETE' }), 'Budget deleted')}>{''}</ConfirmButton>
                    </div>
                  </div>
                </Panel>
              )
            })}
          </div>
        </div>
      )}
      <BudgetModal open={modal.open} budget={modal.budget} onClose={() => setModal({ open: false })} onSaved={() => { setModal({ open: false }); bump() }} />
    </div>
  )
}
