import { Minus, Plus, Target, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Button, ConfirmButton, DynIcon, EmptyState, ErrorNote, Field, Input, Modal, PageHeader, Panel, Progress, Select, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/data'
import { money, shortDate, toNum } from '../lib/format'
import { useApi } from '../lib/hooks'
import { useToast } from '../lib/toast'
import type { Goal } from '../lib/types'

const GOAL_ICONS = ['target', 'headphones', 'laptop', 'plane', 'shield', 'heart', 'dumbbell', 'graduation-cap']

export default function Goals() {
  const { version, bump } = useData()
  const toast = useToast()
  const { data, error, reload } = useApi<Goal[]>('/goals', [version])
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ name: '', target_amount: '', target_date: '', icon: 'target' })
  const [amounts, setAmounts] = useState<Record<string, string>>({})
  const [err, setErr] = useState<string | null>(null)

  async function create(e: React.FormEvent) {
    e.preventDefault(); setErr(null)
    try { await api('/goals', { body: { ...f, target_date: f.target_date || null } }); toast('Goal created'); setOpen(false); setF({ name: '', target_amount: '', target_date: '', icon: 'target' }); bump() } catch (e) { setErr((e as Error).message) }
  }
  async function contribute(g: Goal, sign: 1 | -1) {
    const a = toNum(amounts[g.id])
    if (!a) return
    try { await api(`/goals/${g.id}/contributions`, { body: { amount: (a * sign).toFixed(2) } }); toast(sign > 0 ? `Added ${money(a)} to ${g.name}` : `Withdrew ${money(a)}`); setAmounts({ ...amounts, [g.id]: '' }); bump() } catch (e) { toast((e as Error).message, 'error') }
  }

  return (
    <div>
      <PageHeader title="Goals" subtitle="Saved goal money is set aside from safe-to-spend (toggle in Settings)" actions={<Button variant="primary" icon={Plus} onClick={() => setOpen(true)}>New goal</Button>} />
      {error && <ErrorNote message={error} retry={reload} />}
      {!data ? <Skeleton className="h-64" /> : data.length === 0 ? (
        <Panel><EmptyState icon={Target} title="No goals yet" body="Headphones, a laptop, a trip or an emergency fund — set a target and SENTINEL works out what to save each week." action={<Button variant="primary" onClick={() => setOpen(true)}>Create a goal</Button>} /></Panel>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.map((g, i) => (
            <Panel key={g.id} hud={i === 0} delay={i * 0.05}>
              <div className="flex items-start gap-4">
                <div className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl border border-accent/30 bg-accent/10"><DynIcon name={g.icon} className="h-5 w-5 text-accent" /></div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2"><h3 className="truncate font-semibold">{g.name}</h3><span className="num text-sm text-muted">{Math.round(g.progress * 100)}%</span></div>
                  <div className="num mt-1 text-2xl font-semibold">{money(g.saved)} <span className="text-sm text-muted">of {money(g.target_amount)}</span></div>
                  <Progress value={g.progress} tone={g.progress >= 1 ? 'good' : 'accent'} className="mt-2" label={g.name} />
                </div>
              </div>
              <div className="mt-4 grid grid-cols-3 gap-3 rounded-xl border border-line/10 bg-bg/30 p-3 text-xs">
                <div><div className="text-muted">Remaining</div><div className="num text-sm font-semibold">{money(g.remaining)}</div></div>
                <div><div className="text-muted">Save / week</div><div className="num text-sm font-semibold text-accent">{g.recommended_weekly ? money(g.recommended_weekly) : '—'}</div></div>
                <div><div className="text-muted">Save / month</div><div className="num text-sm font-semibold">{g.recommended_monthly ? money(g.recommended_monthly) : '—'}</div></div>
              </div>
              <div className="mt-2 text-xs text-muted">{g.target_date ? `Target ${shortDate(g.target_date)} · ${g.days_left} days left` : 'No target date — add one for a weekly recommendation'}</div>
              <div className="mt-4 flex gap-2">
                <Input aria-label={`Amount for ${g.name}`} placeholder="Amount" inputMode="decimal" className="h-9" value={amounts[g.id] ?? ''} onChange={(e) => setAmounts({ ...amounts, [g.id]: e.target.value })} />
                <Button size="sm" className="h-9" icon={Plus} onClick={() => contribute(g, 1)}>Add</Button>
                <Button size="sm" className="h-9" variant="ghost" icon={Minus} onClick={() => contribute(g, -1)}>Withdraw</Button>
              </div>
              {g.contributions.length > 0 && (
                <details className="mt-3 text-xs">
                  <summary className="cursor-pointer text-muted hover:text-ink">Contribution history ({g.contributions.length})</summary>
                  <ul className="mt-2 space-y-1">{g.contributions.slice().reverse().map((c) => <li key={c.id} className="flex justify-between"><span className="text-muted">{shortDate(c.contributed_on)}{c.note && ` · ${c.note}`}</span><span className={toNum(c.amount) < 0 ? 'num text-warn' : 'num'}>{money(c.amount, { sign: true })}</span></li>)}</ul>
                </details>
              )}
              <div className="mt-3 flex justify-end"><ConfirmButton size="sm" variant="ghost" icon={Trash2} onConfirm={async () => { await api(`/goals/${g.id}`, { method: 'DELETE' }); toast('Goal deleted'); bump() }}>Delete</ConfirmButton></div>
            </Panel>
          ))}
        </div>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="New savings goal">
        <form onSubmit={create} className="grid gap-4 sm:grid-cols-2">
          <Field label="Goal" className="sm:col-span-2"><Input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Wireless headphones" /></Field>
          <Field label="Target amount"><Input required inputMode="decimal" value={f.target_amount} onChange={(e) => setF({ ...f, target_amount: e.target.value })} /></Field>
          <Field label="Target date"><Input type="date" value={f.target_date} onChange={(e) => setF({ ...f, target_date: e.target.value })} /></Field>
          <Field label="Icon" className="sm:col-span-2"><Select value={f.icon} onChange={(e) => setF({ ...f, icon: e.target.value })}>{GOAL_ICONS.map((i) => <option key={i}>{i}</option>)}</Select></Field>
          {err && <p className="text-sm text-bad sm:col-span-2">{err}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary">Create goal</Button></div>
        </form>
      </Modal>
    </div>
  )
}
