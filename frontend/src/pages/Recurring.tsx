import { CalendarClock, Check, Plus, Radar, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import { Badge, Button, ConfirmButton, cx, EmptyState, ErrorNote, Field, Input, Modal, PageHeader, Panel, Select, Skeleton, Stat } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/data'
import { isoDate, money, shortDate, toNum } from '../lib/format'
import { useApi } from '../lib/hooks'
import { useToast } from '../lib/toast'
import type { Recurring as R } from '../lib/types'

const PER_MONTH: Record<string, number> = { weekly: 52 / 12, monthly: 1, yearly: 1 / 12 }

export default function Recurring() {
  const { version, bump } = useData()
  const toast = useToast()
  const { data, error, reload } = useApi<R[]>('/recurring', [version])
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState(false)
  const [edit, setEdit] = useState<Record<string, { expected_amount: string; next_due_date: string }>>({})
  const [f, setF] = useState({ name: '', expected_amount: '', cadence: 'monthly', next_due_date: isoDate(new Date()), kind: 'subscription', direction: 'debit' })

  const act = async (fn: () => Promise<unknown>, msg: string) => { try { await fn(); toast(msg); bump() } catch (e) { toast((e as Error).message, 'error') } }
  const suggested = data?.filter((r) => r.status === 'suggested') ?? []
  const confirmed = data?.filter((r) => r.status === 'confirmed') ?? []
  const rejected = data?.filter((r) => r.status === 'rejected') ?? []
  const monthlyOut = confirmed.filter((r) => r.direction === 'debit').reduce((s, r) => s + toNum(r.expected_amount) * PER_MONTH[r.cadence], 0)
  const monthlyIn = confirmed.filter((r) => r.direction === 'credit').reduce((s, r) => s + toNum(r.expected_amount) * PER_MONTH[r.cadence], 0)

  const Row = ({ r }: { r: R }) => {
    const e = edit[r.id]
    return (
      <li className="flex flex-col gap-3 rounded-xl border border-line/10 p-3 sm:flex-row sm:items-center">
        <div className={cx('grid h-10 w-10 shrink-0 place-items-center rounded-xl', r.direction === 'credit' ? 'bg-good/10 text-good' : 'bg-accent/10 text-accent')}><CalendarClock className="h-4 w-4" /></div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2"><span className="font-medium">{r.name}</span><Badge>{r.cadence}</Badge><Badge tone={r.kind === 'income' ? 'good' : 'accent'}>{r.kind}</Badge></div>
          <div className="mt-0.5 text-xs text-muted">{r.occurrences ? `Seen ${r.occurrences}× · last ${r.last_seen_date ? shortDate(r.last_seen_date) : '—'} · ` : 'Added manually · '}next {r.next_due_date ? shortDate(r.next_due_date) : '—'}</div>
        </div>
        {e ? (
          <div className="flex flex-wrap gap-2">
            <Input aria-label="Expected amount" className="h-8 w-24" value={e.expected_amount} onChange={(x) => setEdit({ ...edit, [r.id]: { ...e, expected_amount: x.target.value } })} />
            <Input aria-label="Next due date" type="date" className="h-8 w-36" value={e.next_due_date} onChange={(x) => setEdit({ ...edit, [r.id]: { ...e, next_due_date: x.target.value } })} />
            <Button size="sm" onClick={() => act(() => api(`/recurring/${r.id}`, { method: 'PATCH', body: e }), 'Updated').then(() => setEdit({ ...edit, [r.id]: undefined as any }))}>Save</Button>
          </div>
        ) : (
          <div className="num text-right font-semibold">{r.direction === 'credit' ? '+' : ''}{money(r.expected_amount)}</div>
        )}
        <div className="flex gap-1">
          {r.status === 'suggested' && <><Button size="sm" icon={Check} onClick={() => act(() => api(`/recurring/${r.id}`, { method: 'PATCH', body: { status: 'confirmed' } }), `${r.name} confirmed`)}>Confirm</Button><Button size="sm" variant="ghost" icon={X} onClick={() => act(() => api(`/recurring/${r.id}`, { method: 'PATCH', body: { status: 'rejected' } }), 'Rejected — won\'t be suggested again')}>Reject</Button></>}
          {r.status === 'confirmed' && !e && <Button size="sm" variant="ghost" onClick={() => setEdit({ ...edit, [r.id]: { expected_amount: r.expected_amount, next_due_date: r.next_due_date ?? isoDate(new Date()) } })}>Edit</Button>}
          {r.status === 'rejected' && <Button size="sm" variant="ghost" onClick={() => act(() => api(`/recurring/${r.id}`, { method: 'PATCH', body: { status: 'suggested' } }), 'Restored')}>Restore</Button>}
          <ConfirmButton size="sm" variant="ghost" icon={Trash2} onConfirm={() => act(() => api(`/recurring/${r.id}`, { method: 'DELETE' }), 'Deleted')}>{''}</ConfirmButton>
        </div>
      </li>
    )
  }

  return (
    <div>
      <PageHeader title="Recurring" subtitle="Subscriptions, bills and expected income — detected from your history"
        actions={<><Button icon={Radar} loading={busy} onClick={async () => { setBusy(true); await act(() => api('/recurring/detect', { method: 'POST' }), 'Scan complete'); setBusy(false) }}>Scan history</Button><Button variant="primary" icon={Plus} onClick={() => setOpen(true)}>Add</Button></>} />
      {error && <ErrorNote message={error} retry={reload} />}
      <div className="mb-4 grid grid-cols-2 gap-4 md:grid-cols-3">
        <Panel hud><Stat label="Monthly commitments" value={money(monthlyOut.toFixed(0))} sub="confirmed outgoing, per month" /></Panel>
        <Panel><Stat label="Expected income" value={money(monthlyIn.toFixed(0))} tone="good" sub="confirmed incoming, per month" /></Panel>
        <Panel className="col-span-2 md:col-span-1"><Stat label="To review" value={suggested.length} tone={suggested.length ? 'warn' : 'default'} sub="detected patterns" /></Panel>
      </div>
      {!data ? <Skeleton className="h-64" /> : (
        <div className="space-y-4">
          {suggested.length > 0 && <Panel title="Detected — please review" subtitle="Confirm to include in upcoming payments and safe-to-spend"><ul className="space-y-2">{suggested.map((r) => <Row key={r.id} r={r} />)}</ul></Panel>}
          <Panel title="Confirmed">{confirmed.length ? <ul className="space-y-2">{confirmed.map((r) => <Row key={r.id} r={r} />)}</ul> : <EmptyState icon={CalendarClock} title="No confirmed recurring items" body="Scan your history or add a subscription manually." />}</Panel>
          {rejected.length > 0 && <Panel title="Rejected" subtitle="Ignored by detection"><ul className="space-y-2 opacity-70">{rejected.map((r) => <Row key={r.id} r={r} />)}</ul></Panel>}
        </div>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Add recurring item">
        <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); act(() => api('/recurring', { body: { ...f, kind: f.direction === 'credit' ? 'income' : f.kind } }), 'Recurring item added').then(() => setOpen(false)) }}>
          <Field label="Name" className="sm:col-span-2"><Input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Spotify" /></Field>
          <Field label="Amount"><Input required inputMode="decimal" value={f.expected_amount} onChange={(e) => setF({ ...f, expected_amount: e.target.value })} /></Field>
          <Field label="Direction"><Select value={f.direction} onChange={(e) => setF({ ...f, direction: e.target.value })}><option value="debit">Payment</option><option value="credit">Income</option></Select></Field>
          <Field label="Cadence"><Select value={f.cadence} onChange={(e) => setF({ ...f, cadence: e.target.value })}><option value="weekly">Weekly</option><option value="monthly">Monthly</option><option value="yearly">Yearly</option></Select></Field>
          <Field label="Next due"><Input type="date" required value={f.next_due_date} onChange={(e) => setF({ ...f, next_due_date: e.target.value })} /></Field>
          {f.direction === 'debit' && <Field label="Kind" className="sm:col-span-2"><Select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}><option value="subscription">Subscription</option><option value="bill">Bill</option><option value="regular">Regular expense</option></Select></Field>}
          <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary">Add</Button></div>
        </form>
      </Modal>
    </div>
  )
}
