import { Download, KeyRound, Landmark, Plus, Shield, SlidersHorizontal, Tags, Trash2, Wand2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Badge, Button, ConfirmButton, DynIcon, Field, ICON_CHOICES, Input, Modal, PageHeader, Panel, Select, Tabs, Toggle } from '../components/ui'
import { api, download } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useData } from '../lib/data'
import { money, PURPOSE_LABEL } from '../lib/format'
import { useApi } from '../lib/hooks'
import { useToast } from '../lib/toast'
import type { Account, Category, Rule } from '../lib/types'

type Tab = 'general' | 'accounts' | 'categories' | 'rules' | 'privacy'

function General() {
  const { settings, updateSettings } = useAuth()
  const toast = useToast()
  const [f, setF] = useState<Record<string, any>>({})
  useEffect(() => { if (settings) setF({ ...settings }) }, [settings])
  if (!settings) return null
  async function save(e: React.FormEvent) {
    e.preventDefault()
    try {
      await updateSettings({ expected_monthly_income: f.expected_monthly_income, budget_cycle_start_day: Number(f.budget_cycle_start_day), emergency_reserve: f.emergency_reserve, small_txn_threshold: f.small_txn_threshold, reserve_goal_savings: f.reserve_goal_savings, currency: f.currency, timezone: f.timezone })
      toast('Settings saved')
    } catch (err) { toast((err as Error).message, 'error') }
  }
  return (
    <Panel title="Money & budgeting" subtitle="Nothing is hardcoded — every calculation uses these values">
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Field label="Expected monthly income"><Input inputMode="decimal" value={f.expected_monthly_income ?? ''} onChange={(e) => setF({ ...f, expected_monthly_income: e.target.value })} /></Field>
        <Field label="Budget month starts on day"><Select value={f.budget_cycle_start_day ?? 1} onChange={(e) => setF({ ...f, budget_cycle_start_day: e.target.value })}>{Array.from({ length: 28 }, (_, i) => <option key={i + 1}>{i + 1}</option>)}</Select></Field>
        <Field label="Emergency reserve" hint="Excluded from safe-to-spend"><Input inputMode="decimal" value={f.emergency_reserve ?? ''} onChange={(e) => setF({ ...f, emergency_reserve: e.target.value })} /></Field>
        <Field label="'Small transaction' threshold" hint="Used by the small-payments insight"><Input inputMode="decimal" value={f.small_txn_threshold ?? ''} onChange={(e) => setF({ ...f, small_txn_threshold: e.target.value })} /></Field>
        <Field label="Currency"><Select value={f.currency ?? 'INR'} onChange={(e) => setF({ ...f, currency: e.target.value })}>{['INR', 'USD', 'EUR', 'GBP'].map((c) => <option key={c}>{c}</option>)}</Select></Field>
        <Field label="Timezone"><Select value={f.timezone ?? 'Asia/Kolkata'} onChange={(e) => setF({ ...f, timezone: e.target.value })}>{['Asia/Kolkata', 'Asia/Dubai', 'Asia/Singapore', 'Europe/London', 'America/New_York', 'America/Los_Angeles', 'UTC'].map((c) => <option key={c}>{c}</option>)}</Select></Field>
        <div className="flex items-center justify-between rounded-xl border border-line/10 p-3 sm:col-span-2 lg:col-span-3">
          <div><div className="text-sm">Reserve money saved for goals</div><div className="text-xs text-muted">Goal savings sit in your account but are excluded from safe-to-spend</div></div>
          <Toggle label="Reserve goal savings" checked={!!f.reserve_goal_savings} onChange={(v) => setF({ ...f, reserve_goal_savings: v })} />
        </div>
        <div className="sm:col-span-2 lg:col-span-3"><Button variant="primary">Save settings</Button></div>
      </form>
    </Panel>
  )
}

function Accounts() {
  const { version, bump } = useData()
  const toast = useToast()
  const { data } = useApi<Account[]>('/accounts', [version])
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ name: '', kind: 'bank', institution: '', account_mask: '', opening_balance: '0', opening_date: '' })
  const [err, setErr] = useState<string | null>(null)
  return (
    <Panel title="Accounts" subtitle="Balance = opening balance + successful credits − debits since the opening date" action={<Button size="sm" icon={Plus} onClick={() => setOpen(true)}>Add account</Button>}>
      <ul className="divide-y divide-line/[0.07]">
        {data?.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-3 py-3">
            <Landmark className="h-4 w-4 text-accent" />
            <div className="min-w-0 flex-1"><div className="font-medium">{a.name} {a.is_default && <Badge tone="accent">default</Badge>}</div><div className="text-xs text-muted">{a.kind}{a.account_mask && ` · XX${a.account_mask}`} · opened {a.opening_date} with {money(a.opening_balance)}{a.last_reported_balance && ` · bank reported ${money(a.last_reported_balance)}`}</div></div>
            <div className="num font-semibold">{money(a.balance)}</div>
            {!a.is_default && <Button size="sm" variant="ghost" onClick={async () => { await api(`/accounts/${a.id}`, { method: 'PATCH', body: { is_default: true } }); bump() }}>Make default</Button>}
            <ConfirmButton size="sm" variant="ghost" icon={Trash2} onConfirm={async () => { await api(`/accounts/${a.id}`, { method: 'DELETE' }); toast('Account removed (archived if it has history)'); bump() }}>{''}</ConfirmButton>
          </li>
        ))}
      </ul>
      <Modal open={open} onClose={() => setOpen(false)} title="Add account">
        <form className="grid gap-4 sm:grid-cols-2" onSubmit={async (e) => { e.preventDefault(); setErr(null); try { await api('/accounts', { body: { ...f, institution: f.institution || null, account_mask: f.account_mask || null, opening_date: f.opening_date || null } }); toast('Account added'); setOpen(false); bump() } catch (x) { setErr((x as Error).message) } }}>
          <Field label="Name" className="sm:col-span-2"><Input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Type"><Select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}><option value="bank">Bank</option><option value="cash">Cash</option><option value="wallet">Wallet</option><option value="card">Card</option></Select></Field>
          <Field label="Last 4 digits" hint="Matches bank SMS to this account"><Input value={f.account_mask} maxLength={4} onChange={(e) => setF({ ...f, account_mask: e.target.value.replace(/\D/g, '') })} /></Field>
          <Field label="Opening balance"><Input inputMode="decimal" value={f.opening_balance} onChange={(e) => setF({ ...f, opening_balance: e.target.value })} /></Field>
          <Field label="As of date"><Input type="date" value={f.opening_date} onChange={(e) => setF({ ...f, opening_date: e.target.value })} /></Field>
          {err && <p className="text-sm text-bad sm:col-span-2">{err}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary">Add</Button></div>
        </form>
      </Modal>
    </Panel>
  )
}

function Categories() {
  const { version, bump } = useData()
  const toast = useToast()
  const { data } = useApi<Category[]>('/categories', [version])
  const [f, setF] = useState({ name: '', icon: 'tag', color: '#22d3ee' })
  return (
    <Panel title="Categories" subtitle="Add your own; built-in ones can be archived">
      <form className="mb-4 flex flex-wrap gap-2" onSubmit={async (e) => { e.preventDefault(); try { await api('/categories', { body: f }); toast(`Category "${f.name}" created`); setF({ ...f, name: '' }); bump() } catch (x) { toast((x as Error).message, 'error') } }}>
        <Input required placeholder="New category name" className="h-9 min-w-[160px] flex-1" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        <Select aria-label="Icon" className="h-9 w-36" value={f.icon} onChange={(e) => setF({ ...f, icon: e.target.value })}>{ICON_CHOICES.map((i) => <option key={i}>{i}</option>)}</Select>
        <input aria-label="Colour" type="color" value={f.color} onChange={(e) => setF({ ...f, color: e.target.value })} className="h-9 w-12 cursor-pointer rounded-lg border border-line/20 bg-transparent" />
        <Button size="sm" className="h-9" icon={Plus}>Add</Button>
      </form>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {data?.map((c) => (
          <div key={c.id} className={`flex items-center gap-3 rounded-xl border border-line/10 px-3 py-2 ${c.is_archived ? 'opacity-50' : ''}`}>
            <span className="grid h-8 w-8 place-items-center rounded-lg" style={{ background: `${c.color}22` }}><DynIcon name={c.icon} className="h-4 w-4" /></span>
            <span className="flex-1 text-sm">{c.name}</span>
            {!c.is_system && <Badge>custom</Badge>}
            <Button size="sm" variant="ghost" onClick={async () => { await api(`/categories/${c.id}`, { method: 'PATCH', body: { is_archived: !c.is_archived } }); bump() }}>{c.is_archived ? 'Restore' : 'Archive'}</Button>
            {!c.is_system && <ConfirmButton size="sm" variant="ghost" icon={Trash2} onConfirm={async () => { await api(`/categories/${c.id}`, { method: 'DELETE' }); toast('Deleted — its transactions moved to Other'); bump() }}>{''}</ConfirmButton>}
          </div>
        ))}
      </div>
    </Panel>
  )
}

function Rules() {
  const { version, bump } = useData()
  const toast = useToast()
  const { data } = useApi<Rule[]>('/rules', [version])
  const { data: cats } = useApi<Category[]>('/categories')
  const [f, setF] = useState({ match_type: 'keyword', pattern: '', category_id: '', purpose: '' })
  const catName = (id: string | null) => cats?.find((c) => c.id === id)?.name ?? '—'
  return (
    <Panel title="Classification rules" subtitle="Corrections you make are learned here automatically. You can also add your own.">
      <form className="mb-4 flex flex-wrap gap-2" onSubmit={async (e) => { e.preventDefault(); try { await api('/rules', { body: { ...f, category_id: f.category_id || null, purpose: f.purpose || null } }); toast('Rule saved'); setF({ ...f, pattern: '' }); bump() } catch (x) { toast((x as Error).message, 'error') } }}>
        <Select aria-label="Match type" className="h-9 w-32" value={f.match_type} onChange={(e) => setF({ ...f, match_type: e.target.value })}><option value="keyword">Keyword</option><option value="merchant">Merchant</option><option value="upi">UPI ID</option></Select>
        <Input required placeholder="e.g. mess, hostel@ybl" className="h-9 min-w-[160px] flex-1" value={f.pattern} onChange={(e) => setF({ ...f, pattern: e.target.value })} />
        <Select aria-label="Category" className="h-9 w-44" value={f.category_id} onChange={(e) => setF({ ...f, category_id: e.target.value })}><option value="">Category…</option>{cats?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>
        <Select aria-label="Purpose" className="h-9 w-36" value={f.purpose} onChange={(e) => setF({ ...f, purpose: e.target.value })}><option value="">Purpose…</option>{Object.entries(PURPOSE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <Button size="sm" className="h-9" icon={Plus}>Add rule</Button>
      </form>
      {!data?.length ? <p className="text-sm text-muted">No rules yet. Change a transaction's category and SENTINEL will remember it.</p> : (
        <ul className="divide-y divide-line/[0.07]">
          {data.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
              <Badge tone={r.origin === 'correction' ? 'accent' : 'default'}>{r.origin === 'correction' ? 'learned' : 'manual'}</Badge>
              <span className="text-muted">{r.match_type}</span><code className="rounded bg-bg/60 px-1.5 py-0.5 font-mono text-xs">{r.pattern}</code>
              <span>→ {catName(r.category_id)}{r.purpose && ` · ${PURPOSE_LABEL[r.purpose]}`}</span>
              <span className="ml-auto text-xs text-faint">used {r.hit_count}×</span>
              <button aria-label="Delete rule" onClick={async () => { await api(`/rules/${r.id}`, { method: 'DELETE' }); bump() }} className="text-faint hover:text-bad"><Trash2 className="h-4 w-4" /></button>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}

function ChangePassword() {
  const { logout } = useAuth()
  const toast = useToast()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      await api('/auth/change-password', { body: { current_password: current, new_password: next } })
      toast('Password changed. Sign in again with your new password.')
      await logout() // the server signed out every device, this one included
    } catch (err) {
      toast((err as Error).message, 'error')
      setBusy(false)
    }
  }
  return (
    <Panel title="Change password" subtitle="Signs you out on every device">
      <form onSubmit={submit} className="space-y-3">
        <Field label="Current password"><Input type="password" required value={current} onChange={(e) => setCurrent(e.target.value)} autoComplete="current-password" /></Field>
        <Field label="New password" hint="At least 8 characters, mixing letters and numbers"><Input type="password" required minLength={8} value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" /></Field>
        <Button type="submit" icon={KeyRound} loading={busy}>Change password</Button>
      </form>
    </Panel>
  )
}

function Privacy() {
  const { user, logout } = useAuth()
  const toast = useToast()
  const [pw, setPw] = useState('')
  const [open, setOpen] = useState(false)
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel title="Export your data" subtitle="Everything SENTINEL stores about you, as JSON">
        <p className="mb-4 text-sm text-muted">Includes transactions, people, budgets, goals, rules and ingestion records (parsed fields only — raw messages are never stored).</p>
        <Button icon={Download} onClick={() => download('/privacy/export', 'sentinel-export.json').catch((e) => toast(e.message, 'error'))}>Download export</Button>
      </Panel>
      {!user?.is_demo && <ChangePassword />}
      <Panel title="Delete account" subtitle="Permanent and immediate">
        <p className="mb-4 text-sm text-muted">Deletes your account and every financial record. This cannot be undone.</p>
        <Button variant="danger" icon={Trash2} onClick={() => setOpen(true)}>Delete my account</Button>
      </Panel>
      <Panel title="Security" className="lg:col-span-2">
        <ul className="grid gap-2 text-sm text-muted sm:grid-cols-2">
          {['Passwords hashed with bcrypt', 'Short-lived access tokens (15 min) held in memory', 'Rotating refresh tokens in an httpOnly cookie, with reuse detection', 'Every query scoped to your user id — other users get 404', 'Rate-limited sign-in and ingestion', 'Raw SMS / notification text never stored or logged'].map((t) => <li key={t} className="flex gap-2"><Shield className="h-4 w-4 shrink-0 text-accent" />{t}</li>)}
        </ul>
      </Panel>
      <Modal open={open} onClose={() => setOpen(false)} title="Delete account permanently?">
        <form onSubmit={async (e) => { e.preventDefault(); try { await api('/privacy/delete-account', { body: { password: pw } }); await logout() } catch (x) { toast((x as Error).message, 'error') } }} className="space-y-4">
          <p className="text-sm text-muted">Type your password to confirm. {user?.is_demo && 'Demo accounts need no password.'}</p>
          {!user?.is_demo && <Input type="password" required value={pw} onChange={(e) => setPw(e.target.value)} aria-label="Password" />}
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button variant="danger">Delete everything</Button></div>
        </form>
      </Modal>
    </div>
  )
}

export default function SettingsPage() {
  const [tab, setTab] = useState<Tab>('general')
  const icons = { general: SlidersHorizontal, accounts: Landmark, categories: Tags, rules: Wand2, privacy: Shield }
  const Icon = icons[tab]
  return (
    <div>
      <PageHeader title="Settings" subtitle={<span className="inline-flex items-center gap-1.5"><Icon className="h-3.5 w-3.5" />Configure SENTINEL</span>} />
      <div className="mb-4 overflow-x-auto"><Tabs value={tab} onChange={setTab} options={[{ value: 'general', label: 'General' }, { value: 'accounts', label: 'Accounts' }, { value: 'categories', label: 'Categories' }, { value: 'rules', label: 'Rules' }, { value: 'privacy', label: 'Data & privacy' }]} /></div>
      {tab === 'general' && <General />}
      {tab === 'accounts' && <Accounts />}
      {tab === 'categories' && <Categories />}
      {tab === 'rules' && <Rules />}
      {tab === 'privacy' && <Privacy />}
    </div>
  )
}
