import { ArrowDownLeft, ArrowUpRight, Plus, Trash2, Users } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api } from '../lib/api'
import { fromLocalInput, METHOD_LABEL, money, NATURE_LABEL, PURPOSE_LABEL, toLocalInput } from '../lib/format'
import { assigned, isBalanced, splitEqually } from '../lib/split'
import { useToast } from '../lib/toast'
import type { Account, Category, Person, Transaction } from '../lib/types'
import { Button, ConfirmButton, cx, Field, Input, Modal, Select, Toggle } from './ui'

const DEBIT_NATURES = ['expense', 'loan_given', 'repayment', 'transfer_out']
const CREDIT_NATURES = ['income', 'refund', 'reversal', 'reimbursement', 'borrowed', 'transfer_in']
const NEEDS_PERSON = ['loan_given', 'repayment', 'reimbursement', 'borrowed']

const NATURE_HELP: Record<string, string> = {
  expense: 'Money you spent. Counts toward spending.',
  loan_given: 'Money you lent. Tracked as owed back — not spending.',
  repayment: 'Paying someone back. Reduces what you owe — not spending.',
  transfer_out: 'Moving money between your own accounts.',
  income: 'Money you earned or received (pocket money, salary).',
  refund: 'Money returned for a purchase. Reduces spending — not income.',
  reversal: 'A failed debit returned by the bank.',
  reimbursement: 'Someone paying you back. Reduces what they owe — not income.',
  borrowed: 'Money you borrowed. You owe it back — not income.',
  transfer_in: 'Moving money between your own accounts.',
}

interface Props { open: boolean; onClose: () => void; onSaved: (t: Transaction) => void; txn?: Transaction | null; preset?: Record<string, unknown> }

export default function TransactionForm({ open, onClose, onSaved, txn, preset }: Props) {
  const toast = useToast()
  const [cats, setCats] = useState<Category[]>([])
  const [people, setPeople] = useState<Person[]>([])
  const [accounts, setAccounts] = useState<Account[]>([])
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [f, setF] = useState<Record<string, any>>({})
  const [splitOn, setSplitOn] = useState(false)
  const [paidByOn, setPaidByOn] = useState(false)
  const [splits, setSplits] = useState<{ person_id: string; share_amount: string }[]>([])

  useEffect(() => {
    if (!open) return
    setError(null)
    Promise.all([api<Category[]>('/categories'), api<Person[]>('/people'), api<Account[]>('/accounts')])
      .then(([c, p, a]) => { setCats(c.filter((x) => !x.is_archived)); setPeople(p.filter((x) => !x.is_archived)); setAccounts(a) })
      .catch((e) => setError(e.message))
    const base = txn
      ? { ...txn, occurred_at: toLocalInput(txn.occurred_at), tags: txn.tags.join(', '), my_share: txn.my_share ?? '' }
      : { amount: '', direction: 'debit', nature: 'expense', occurred_at: toLocalInput(), counterparty: '', upi_id: '', payment_method: 'upi',
          account_id: '', category_id: '', purpose: 'personal', person_id: '', notes: '', tags: '', reference_number: '', description: '', my_share: '', paid_by_person_id: '', status: 'success', ...preset }
    setF(base)
    setSplitOn(!!txn?.splits?.length)
    setPaidByOn(!!txn?.paid_by_person_id)
    setSplits(txn?.splits?.map((s) => ({ person_id: s.person_id, share_amount: s.share_amount })) ?? [])
  }, [open, txn, preset])

  const set = (k: string, v: unknown) => setF((x) => ({ ...x, [k]: v }))
  const natures = f.direction === 'credit' ? CREDIT_NATURES : DEBIT_NATURES
  const splitTotal = useMemo(() => assigned(f.my_share, splits.map((x) => x.share_amount)), [splits, f.my_share])
  const balanced = isBalanced(f.amount, f.my_share, splits.map((x) => x.share_amount))

  function doSplitEqually() {
    const r = splitEqually(f.amount, splits.length)
    if (!r) return
    set('my_share', r.mine)
    setSplits(splits.map((s) => ({ ...s, share_amount: r.each })))
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    const body: Record<string, unknown> = {
      amount: f.amount, direction: f.direction, nature: f.nature, status: f.status, occurred_at: fromLocalInput(f.occurred_at),
      counterparty: f.counterparty || null, upi_id: f.upi_id || null, payment_method: f.payment_method,
      account_id: f.account_id || null, category_id: f.category_id || null, purpose: f.purpose, person_id: f.person_id || null,
      notes: f.notes || null, description: f.description || null, reference_number: f.reference_number || null,
      tags: String(f.tags || '').split(',').map((t: string) => t.trim()).filter(Boolean),
      my_share: splitOn && f.my_share !== '' ? f.my_share : null,
      splits: splitOn ? splits.filter((s) => s.person_id && s.share_amount) : [],
      paid_by_person_id: paidByOn ? f.paid_by_person_id || null : null,
    }
    if (!txn && !body.category_id) delete body.category_id
    setSaving(true)
    try {
      const saved = txn
        ? await api<Transaction>(`/transactions/${txn.id}`, { method: 'PATCH', body })
        : await api<Transaction>('/transactions', { body })
      toast(txn ? 'Transaction updated' : `Saved ${money(saved.amount)} ${saved.direction === 'debit' ? 'to' : 'from'} ${saved.counterparty ?? 'transaction'}${!txn && !f.category_id ? ` · auto-categorised as ${saved.category?.name}` : ''}`)
      onSaved(saved)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }

  async function remove() {
    if (!txn) return
    try {
      await api(`/transactions/${txn.id}`, { method: 'DELETE' })
      toast('Transaction deleted')
      onSaved(txn)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title={txn ? 'Edit transaction' : 'New transaction'} wide>
      <form onSubmit={submit} className="space-y-5">
        <div className="grid grid-cols-2 gap-2">
          {(['debit', 'credit'] as const).map((d) => (
            <button type="button" key={d} onClick={() => { set('direction', d); set('nature', d === 'debit' ? 'expense' : 'income') }}
              className={cx('flex items-center justify-center gap-2 rounded-xl border py-2.5 text-sm font-medium transition',
                f.direction === d ? (d === 'debit' ? 'border-crimson/50 bg-crimson/10 text-ink' : 'border-good/50 bg-good/10 text-ink') : 'border-line/15 text-muted hover:text-ink')}>
              {d === 'debit' ? <ArrowUpRight className="h-4 w-4 text-crimson" /> : <ArrowDownLeft className="h-4 w-4 text-good" />}
              {d === 'debit' ? 'Money out' : 'Money in'}
            </button>
          ))}
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Amount (₹)" className="sm:col-span-1">
            <Input required inputMode="decimal" placeholder="0.00" value={f.amount ?? ''} onChange={(e) => set('amount', e.target.value.replace(/[^\d.]/g, ''))} className="num text-lg" autoFocus={!txn} />
          </Field>
          <Field label="Type" hint={NATURE_HELP[f.nature]} className="sm:col-span-2">
            <Select value={f.nature ?? ''} onChange={(e) => set('nature', e.target.value)}>
              {natures.map((n) => <option key={n} value={n}>{NATURE_LABEL[n]}</option>)}
            </Select>
          </Field>
          <Field label={f.direction === 'debit' ? 'Paid to' : 'Received from'}>
            <Input placeholder="Merchant or person" value={f.counterparty ?? ''} onChange={(e) => set('counterparty', e.target.value)} maxLength={160} />
          </Field>
          <Field label="Date & time">
            <Input type="datetime-local" required value={f.occurred_at ?? ''} onChange={(e) => set('occurred_at', e.target.value)} />
          </Field>
          <Field label="Payment method">
            <Select value={f.payment_method ?? 'upi'} onChange={(e) => set('payment_method', e.target.value)}>
              {Object.entries(METHOD_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </Select>
          </Field>
          <Field label="Category" hint={!txn && !f.category_id ? 'Leave empty to auto-categorise' : undefined}>
            <Select value={f.category_id ?? ''} onChange={(e) => set('category_id', e.target.value)}>
              <option value="">{txn ? '— none —' : 'Auto-detect'}</option>
              {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </Field>
          <Field label="Spent for (purpose)">
            <Select value={f.purpose ?? 'personal'} onChange={(e) => set('purpose', e.target.value)} disabled={splitOn}>
              {Object.entries(PURPOSE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </Select>
          </Field>
          <Field label={NEEDS_PERSON.includes(f.nature) ? 'Person (required)' : 'Person'}>
            <Select value={f.person_id ?? ''} onChange={(e) => set('person_id', e.target.value)} required={NEEDS_PERSON.includes(f.nature)}>
              <option value="">— none —</option>
              {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
          </Field>
          <Field label="Account">
            <Select value={f.account_id ?? ''} onChange={(e) => set('account_id', e.target.value)} disabled={paidByOn}>
              <option value="">Default account</option>
              {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </Select>
          </Field>
          <Field label="UPI ID">
            <Input placeholder="name@bank" value={f.upi_id ?? ''} onChange={(e) => set('upi_id', e.target.value)} />
          </Field>
          <Field label="Reference no.">
            <Input placeholder="Optional" value={f.reference_number ?? ''} onChange={(e) => set('reference_number', e.target.value)} />
          </Field>
          <Field label="Status">
            <Select value={f.status ?? 'success'} onChange={(e) => set('status', e.target.value)}>
              <option value="success">Successful</option><option value="pending">Pending</option><option value="failed">Failed</option>
            </Select>
          </Field>
        </div>

        {f.direction === 'debit' && f.nature === 'expense' && (
          <div className="space-y-3 rounded-xl border border-line/10 bg-bg/40 p-4">
            <div className="flex items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2 text-sm font-medium"><Users className="h-4 w-4 text-accent" />Split this bill</div>
                <p className="text-xs text-muted">Only your share counts as your spending; the rest is owed back to you.</p>
              </div>
              <Toggle label="Split this bill" checked={splitOn} onChange={(v) => { setSplitOn(v); if (v) { setPaidByOn(false); if (!splits.length) setSplits([{ person_id: '', share_amount: '' }]) } }} />
            </div>
            {splitOn && (
              <div className="space-y-2">
                <div className="grid grid-cols-[1fr_120px] items-center gap-2">
                  <span className="text-sm text-muted">My share</span>
                  <Input inputMode="decimal" aria-label="My share" value={f.my_share ?? ''} onChange={(e) => set('my_share', e.target.value)} placeholder="0.00" />
                </div>
                {splits.map((s, i) => (
                  <div key={i} className="grid grid-cols-[1fr_120px_36px] items-center gap-2">
                    <Select aria-label={`Split person ${i + 1}`} value={s.person_id} onChange={(e) => setSplits(splits.map((x, j) => (j === i ? { ...x, person_id: e.target.value } : x)))}>
                      <option value="">Choose person…</option>
                      {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </Select>
                    <Input inputMode="decimal" aria-label={`Share for person ${i + 1}`} value={s.share_amount} onChange={(e) => setSplits(splits.map((x, j) => (j === i ? { ...x, share_amount: e.target.value } : x)))} placeholder="0.00" />
                    <button type="button" aria-label="Remove person" onClick={() => setSplits(splits.filter((_, j) => j !== i))} className="grid h-9 place-items-center rounded-lg text-faint hover:text-bad"><Trash2 className="h-4 w-4" /></button>
                  </div>
                ))}
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Button type="button" size="sm" icon={Plus} onClick={() => setSplits([...splits, { person_id: '', share_amount: '' }])}>Add person</Button>
                  <Button type="button" size="sm" variant="ghost" onClick={doSplitEqually}>Split equally</Button>
                  <span className={cx('ml-auto text-xs', balanced ? 'text-good' : 'text-warn')}>
                    {money(splitTotal, { decimals: true })} of {money(f.amount || 0, { decimals: true })} assigned
                  </span>
                </div>
                {!people.length && <p className="text-xs text-warn">Add people on the People page first.</p>}
              </div>
            )}
            <div className="flex items-center justify-between gap-4 border-t border-line/10 pt-3">
              <div>
                <div className="text-sm font-medium">Someone else paid for me</div>
                <p className="text-xs text-muted">Counts as your spending and as money you owe them. Your bank balance is unchanged.</p>
              </div>
              <Toggle label="Someone else paid" checked={paidByOn} onChange={(v) => { setPaidByOn(v); if (v) setSplitOn(false) }} />
            </div>
            {paidByOn && (
              <Select value={f.paid_by_person_id ?? ''} onChange={(e) => set('paid_by_person_id', e.target.value)} required>
                <option value="">Who paid?</option>
                {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </Select>
            )}
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Description"><Input value={f.description ?? ''} onChange={(e) => set('description', e.target.value)} maxLength={500} /></Field>
          <Field label="Tags" hint="Comma separated"><Input value={f.tags ?? ''} onChange={(e) => set('tags', e.target.value)} placeholder="trip, college" /></Field>
          <Field label="Notes" className="sm:col-span-2"><Input value={f.notes ?? ''} onChange={(e) => set('notes', e.target.value)} /></Field>
        </div>

        {error && <p className="rounded-xl border border-bad/30 bg-bad/10 px-3 py-2 text-sm text-bad" role="alert">{error}</p>}

        <div className="flex items-center gap-2">
          {txn && <ConfirmButton variant="danger" icon={Trash2} onConfirm={remove} label="Really delete?">Delete</ConfirmButton>}
          <div className="ml-auto flex gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
            <Button type="submit" variant="primary" loading={saving}>{txn ? 'Save changes' : 'Add transaction'}</Button>
          </div>
        </div>
      </form>
    </Modal>
  )
}
