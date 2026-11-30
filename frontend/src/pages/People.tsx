import { ArrowLeft, HandCoins, Pencil, Plus, Trash2, UserPlus, Users } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import TxnRow from '../components/TxnRow'
import { Badge, Button, ConfirmButton, cx, EmptyState, ErrorNote, Field, Input, Modal, PageHeader, Panel, Select, Skeleton, Stat, Tabs } from '../components/ui'
import TransactionForm from '../components/TransactionForm'
import { api } from '../lib/api'
import { useData } from '../lib/data'
import { isoDate, money, relativeDay, shortDate, toNum } from '../lib/format'
import { useApi } from '../lib/hooks'
import { useToast } from '../lib/toast'
import type { Person, Transaction } from '../lib/types'

const KIND_LABEL: Record<string, string> = { loan_given: 'Lent to them', repayment: 'You paid back', reimbursement: 'They paid you back', borrowed: 'You borrowed', split_share: 'Their share of a bill', paid_for_me: 'They paid for you' }

function PersonModal({ open, onClose, person, onSaved }: { open: boolean; onClose: () => void; person?: Person | null; onSaved: () => void }) {
  const toast = useToast()
  const [f, setF] = useState<Record<string, string>>({})
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const val = (k: keyof Person) => f[k] ?? ((person?.[k] as string) || '')
  async function save(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true); setErr(null)
    const body = { name: val('name'), relationship_type: val('relationship_type') || 'friend', phone: val('phone') || null, email: val('email') || null, upi_id: val('upi_id') || null, notes: val('notes') || null }
    try {
      await api(person ? `/people/${person.id}` : '/people', { method: person ? 'PATCH' : 'POST', body })
      toast(person ? 'Saved' : `${body.name} added`)
      setF({}); onSaved()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={person ? `Edit ${person.name}` : 'Add a person'}>
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <Field label="Name"><Input required value={val('name')} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Relationship"><Select value={val('relationship_type') || 'friend'} onChange={(e) => setF({ ...f, relationship_type: e.target.value })}><option value="friend">Friend</option><option value="family">Family</option><option value="other">Other</option></Select></Field>
        <Field label="UPI ID" hint="Payments to this UPI ID are auto-linked"><Input placeholder="name@bank" value={val('upi_id')} onChange={(e) => setF({ ...f, upi_id: e.target.value })} /></Field>
        <Field label="Phone (optional)"><Input value={val('phone')} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field>
        <Field label="Email (optional)" className="sm:col-span-2"><Input type="email" value={val('email')} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        {err && <p className="text-sm text-bad sm:col-span-2">{err}</p>}
        <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={busy}>Save</Button></div>
      </form>
    </Modal>
  )
}

function SettleModal({ person, open, onClose, onDone }: { person: Person; open: boolean; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const bal = toNum(person.balance)
  const [amount, setAmount] = useState(String(Math.abs(bal) || ''))
  const [direction, setDirection] = useState<'received' | 'paid'>(bal < 0 ? 'paid' : 'received')
  const [note, setNote] = useState('')
  const [date, setDate] = useState(isoDate(new Date()))
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setErr(null)
    try {
      const r = await api<{ new_balance: string }>(`/people/${person.id}/settle`, { body: { amount, direction, note: note || null, settled_on: date } })
      toast(`Settlement recorded. New balance with ${person.name}: ${money(r.new_balance)}`)
      onDone()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={`Settle up with ${person.name}`}>
      <form onSubmit={submit} className="space-y-4">
        <Tabs value={direction} onChange={setDirection} options={[{ value: 'received', label: `${person.name} paid me` }, { value: 'paid', label: `I paid ${person.name}` }]} />
        <p className="text-xs text-muted">{direction === 'received' ? 'Recorded as a reimbursement: reduces what they owe and is not counted as income.' : 'Recorded as a repayment: reduces what you owe and is not counted as new spending.'}</p>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Amount"><Input required inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
          <Field label="Date"><Input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
        </div>
        <Field label="Note"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. pizza share" /></Field>
        {err && <p className="text-sm text-bad">{err}</p>}
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={busy} icon={HandCoins}>Record settlement</Button></div>
      </form>
    </Modal>
  )
}

function PersonDetail({ id }: { id: string }) {
  const { version, bump } = useData()
  const nav = useNavigate()
  const toast = useToast()
  const { data, error, reload } = useApi<{ person: Person; ledger: any[]; settlements: any[]; spending: Transaction[] }>(`/people/${id}`, [version])
  const [settle, setSettle] = useState(false)
  const [edit, setEdit] = useState(false)
  const [txnPreset, setTxnPreset] = useState<Record<string, unknown> | undefined>()
  const [editingTxn, setEditingTxn] = useState<Transaction | null>(null)
  if (error) return <ErrorNote message={error} retry={reload} />
  if (!data) return <Skeleton className="h-96" />
  const p = data.person
  const bal = toNum(p.balance)
  return (
    <div>
      <Link to="/people" className="mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-ink"><ArrowLeft className="h-4 w-4" />People</Link>
      <PageHeader title={p.name} subtitle={[p.relationship_type, p.upi_id, p.phone].filter(Boolean).join(' · ')}
        actions={<>
          <Button icon={Pencil} onClick={() => setEdit(true)}>Edit</Button>
          <Button icon={Plus} onClick={() => setTxnPreset({ direction: 'debit', nature: 'loan_given', person_id: p.id, counterparty: p.name, purpose: 'loan' })}>Record loan</Button>
          <Button variant="primary" icon={HandCoins} onClick={() => setSettle(true)}>Settle up</Button>
        </>} />
      <div className="grid gap-4 md:grid-cols-4">
        <Panel hud><Stat label="Balance" value={bal === 0 ? 'Settled' : money(Math.abs(bal))} tone={bal > 0 ? 'good' : bal < 0 ? 'warn' : 'default'} sub={bal > 0 ? `${p.name} owes you` : bal < 0 ? `you owe ${p.name}` : 'nothing outstanding'} /></Panel>
        <Panel><Stat label="Spent on them" value={money(p.spent_for)} sub="treats, gifts, social" /></Panel>
        <Panel><Stat label="Paid back / lent to you" value={money(p.received_from)} tone="good" sub="repayments, reimbursements, money borrowed (not income)" /></Panel>
        <Panel><Stat label="Transactions" value={p.transaction_count} sub={p.last_activity ? `last ${relativeDay(p.last_activity)}` : 'no activity'} /></Panel>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Panel title="Ledger" subtitle="Every entry that changes who owes whom">
          {data.ledger.length ? (
            <ul className="divide-y divide-line/[0.07]">
              {data.ledger.slice().reverse().map((r) => (
                <li key={r.transaction_id + r.kind} className="flex items-center gap-3 py-2.5 text-sm">
                  <div className="min-w-0 flex-1"><div>{KIND_LABEL[r.kind] ?? r.kind}</div><div className="truncate text-[11px] text-muted">{shortDate(r.occurred_at)} · {r.description}</div></div>
                  <div className={cx('num text-right font-semibold', toNum(r.delta) > 0 ? 'text-good' : 'text-warn')}>{toNum(r.delta) > 0 ? '+' : '−'}{money(Math.abs(toNum(r.delta)))}</div>
                  <div className="num w-24 text-right text-xs text-muted">bal {money(r.running_balance)}</div>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="No ledger entries" body="Loans, split bills and settlements with this person appear here." />}
          {data.settlements.length > 0 && (
            <div className="mt-4 border-t border-line/10 pt-3">
              <div className="label mb-2">Settlement history</div>
              {data.settlements.map((s) => <div key={s.id} className="flex justify-between py-1 text-sm"><span className="text-muted">{shortDate(s.settled_on)} · {s.direction === 'received' ? 'received' : 'paid'}{s.note ? ` · ${s.note}` : ''}</span><span className="num">{money(s.amount)}</span></div>)}
            </div>
          )}
        </Panel>
        <Panel title="Spending involving them" subtitle="Most recent first">
          {data.spending.length ? <div className="-mx-2">{data.spending.map((t) => <TxnRow key={t.id} t={t} onClick={() => setEditingTxn(t)} />)}</div> : <EmptyState title="No spending linked" />}
        </Panel>
      </div>
      <div className="mt-4"><ConfirmButton variant="ghost" icon={Trash2} label="Delete this person?" onConfirm={async () => { try { await api(`/people/${p.id}`, { method: 'DELETE' }); toast(`${p.name} removed`); nav('/people') } catch (e) { toast((e as Error).message, 'error') } }}>Delete person</ConfirmButton></div>
      {settle && <SettleModal person={p} open={settle} onClose={() => setSettle(false)} onDone={() => { setSettle(false); bump() }} />}
      <PersonModal open={edit} onClose={() => setEdit(false)} person={p} onSaved={() => { setEdit(false); bump() }} />
      <TransactionForm open={!!txnPreset} preset={txnPreset} onClose={() => setTxnPreset(undefined)} onSaved={() => { setTxnPreset(undefined); bump() }} />
      <TransactionForm open={!!editingTxn} txn={editingTxn} onClose={() => setEditingTxn(null)} onSaved={() => { setEditingTxn(null); bump() }} />
    </div>
  )
}

export default function People() {
  const { id } = useParams()
  const { version, bump } = useData()
  const { data, error, reload } = useApi<Person[]>('/people', [version])
  const [adding, setAdding] = useState(false)
  if (id) return <PersonDetail id={id} />
  const owed = data?.filter((p) => toNum(p.balance) > 0).reduce((s, p) => s + toNum(p.balance), 0) ?? 0
  const owe = data?.filter((p) => toNum(p.balance) < 0).reduce((s, p) => s - toNum(p.balance), 0) ?? 0
  return (
    <div>
      <PageHeader title="People & Splits" subtitle="Friends, family, loans and shared bills" actions={<Button variant="primary" icon={UserPlus} onClick={() => setAdding(true)}>Add person</Button>} />
      {error && <ErrorNote message={error} retry={reload} />}
      <div className="mb-4 grid grid-cols-2 gap-4">
        <Panel hud><Stat label="Owed to you" value={money(owed)} tone="good" /></Panel>
        <Panel><Stat label="You owe" value={money(owe)} tone={owe > 0 ? 'warn' : 'default'} /></Panel>
      </div>
      {!data ? <Skeleton className="h-64" /> : data.length === 0 ? (
        <Panel><EmptyState icon={Users} title="No people yet" body="Add friends and family to track treats, split bills and loans." action={<Button variant="primary" onClick={() => setAdding(true)}>Add person</Button>} /></Panel>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((p) => {
            const bal = toNum(p.balance)
            return (
              <Link key={p.id} to={`/people/${p.id}`} className="panel group p-4 transition hover:border-accent/30">
                <div className="flex items-center gap-3">
                  <div className="grid h-11 w-11 place-items-center rounded-full bg-gradient-to-br from-accent/30 to-crimson/30 font-display font-semibold">{p.name[0]}</div>
                  <div className="min-w-0 flex-1"><div className="truncate font-medium group-hover:text-accent">{p.name}</div><div className="truncate text-xs text-muted">{p.upi_id ?? p.relationship_type}</div></div>
                  {bal > 0 ? <Badge tone="good">owes {money(bal)}</Badge> : bal < 0 ? <Badge tone="warn">you owe {money(-bal)}</Badge> : <Badge>settled</Badge>}
                </div>
                <div className="mt-4 grid grid-cols-3 gap-2 border-t border-line/10 pt-3 text-xs">
                  <div><div className="text-muted">Spent on</div><div className="num text-sm font-semibold">{money(p.spent_for)}</div></div>
                  <div><div className="text-muted">Paid back</div><div className="num text-sm font-semibold">{money(p.received_from)}</div></div>
                  <div><div className="text-muted">Txns</div><div className="num text-sm font-semibold">{p.transaction_count}</div></div>
                </div>
              </Link>
            )
          })}
        </div>
      )}
      <PersonModal open={adding} onClose={() => setAdding(false)} onSaved={() => { setAdding(false); bump() }} />
    </div>
  )
}
