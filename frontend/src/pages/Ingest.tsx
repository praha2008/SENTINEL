import { CheckCircle2, ClipboardPaste, Copy, Info, MessageSquareText, ScanLine, ShieldAlert, Smartphone, XCircle } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, cx, EmptyState, ErrorNote, PageHeader, Panel, Toggle } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useData } from '../lib/data'
import { dateTime, money } from '../lib/format'
import { useApi } from '../lib/hooks'
import { useToast } from '../lib/toast'
import type { IngestEvent, Transaction } from '../lib/types'

const SAMPLES = [
  'Your A/c XX1234 is debited by Rs.180.00 on {d} through UPI to RAHUL@OKAXIS. Avl Bal: Rs.2820.',
  'Sent Rs.250.00 From HDFC Bank A/C *1234 To SWIGGY On {n} Ref 433512345{r}',
  'Credit Alert! Rs.500.00 credited to HDFC Bank A/c XX1234 on {n} from VPA priya.s@okicici (UPI 433598765{r})',
  '482913 is your OTP for a transaction of Rs.95.00. Do not share it with anyone.',
  'Your transaction of Rs.120.00 to rapido@ybl has failed.',
]
const STATUS_TONE: Record<string, 'good' | 'warn' | 'bad' | 'accent' | 'default'> = { created: 'good', updated: 'accent', duplicate: 'warn', ignored: 'default', needs_review: 'warn', rejected: 'bad' }

function sample(i: number) {
  const d = new Date()
  const mon = d.toLocaleString('en-US', { month: 'short' })
  return SAMPLES[i]
    .replace('{d}', `${String(d.getDate()).padStart(2, '0')}-${mon}-${String(d.getFullYear()).slice(2)}`)
    .replace('{n}', `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${String(d.getFullYear()).slice(2)}`)
    .replace('{r}', String(Math.floor(Math.random() * 900 + 100)))
}

export default function Ingest() {
  const { settings, updateSettings } = useAuth()
  const { version, bump } = useData()
  const toast = useToast()
  const [text, setText] = useState('')
  const [preview, setPreview] = useState<any>(null)
  const [result, setResult] = useState<{ status: string; reason: string | null; message_type: string; confidence: number; transaction: Transaction | null } | null>(null)
  const [busy, setBusy] = useState(false)
  const { data: events, error, reload } = useApi<IngestEvent[]>('/ingest/events?limit=30', [version])
  const review = events?.filter((e) => e.status === 'needs_review') ?? []

  async function doPreview() {
    if (text.trim().length < 5) return
    try { setPreview(await api('/ingest/parse', { body: { text } })); setResult(null) } catch (e) { toast((e as Error).message, 'error') }
  }
  async function doIngest() {
    setBusy(true)
    try {
      const r = await api<any>('/ingest/message', { body: { text, channel: 'paste' } })
      setResult(r); setPreview(null)
      toast(r.status === 'created' ? `Captured ${money(r.transaction.amount)} · ${r.transaction.category?.name}` : r.reason ?? r.status, r.status === 'created' ? 'success' : 'info')
      if (r.status === 'created' || r.status === 'updated') setText('')
      bump()
    } catch (e) { toast((e as Error).message, 'error') } finally { setBusy(false) }
  }

  return (
    <div>
      <PageHeader title="Auto-Capture" subtitle="Turn bank SMS and payment notifications into structured transactions" />
      <div className="grid gap-4 lg:grid-cols-5">
        <div className="space-y-4 lg:col-span-3">
          <Panel hud title="Paste a bank message" subtitle="Deterministic parsing: amounts are extracted by explicit rules, never guessed by AI">
            <textarea value={text} onChange={(e) => { setText(e.target.value); setPreview(null); setResult(null) }} rows={4} maxLength={2000}
              placeholder="e.g. Your A/c XX1234 is debited by Rs.180.00 on 30-Nov-26 through UPI to RAHUL@OKAXIS…" aria-label="Bank message"
              className="input h-auto resize-y py-3 font-mono text-xs leading-relaxed" />
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <Button icon={ScanLine} onClick={doPreview} disabled={text.trim().length < 5}>Preview parse</Button>
              <Button variant="primary" icon={ClipboardPaste} onClick={doIngest} loading={busy} disabled={text.trim().length < 5}>Capture transaction</Button>
              <span className="ml-auto text-xs text-faint">Try a sample:</span>
              {SAMPLES.map((_, i) => <Button key={i} size="sm" variant="ghost" icon={Copy} onClick={() => { setText(sample(i)); setPreview(null); setResult(null) }}>{i + 1}</Button>)}
            </div>
            {(preview || result) && (() => {
              const p = preview?.parsed ?? result?.transaction ?? null
              const type = preview?.message_type ?? result?.message_type
              return (
                <div className="mt-4 rounded-xl border border-line/10 bg-bg/40 p-4">
                  <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
                    <span className="label">Detected</span><Badge tone={['debit', 'credit', 'refund', 'reversal'].includes(type) ? 'accent' : 'default'}>{type}</Badge>
                    {result && <Badge tone={STATUS_TONE[result.status]}>{result.status}</Badge>}
                    {result?.reason && <span className="text-xs text-muted">{result.reason}</span>}
                    {preview && <span className="text-xs text-muted">confidence {(preview.parsed.confidence * 100).toFixed(0)}%</span>}
                  </div>
                  {preview && preview.is_transaction && (
                    <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
                      {[['Amount', p.amount ? money(p.amount) : '—'], ['Direction', p.direction], ['Counterparty', p.counterparty], ['UPI ID', p.upi_id], ['Account', p.account_mask ? `XX${p.account_mask}` : null], ['Reference', p.reference], ['Date', p.occurred_at ? dateTime(p.occurred_at) : null], ['Avl. balance', p.available_balance ? money(p.available_balance) : null], ['Bank / format', [p.bank, p.template].filter(Boolean).join(' · ') || 'generic']].map(([k, v]) => (
                        <div key={k as string}><dt className="text-[11px] text-muted">{k}</dt><dd className="truncate font-medium">{v || <span className="text-faint">—</span>}</dd></div>
                      ))}
                    </dl>
                  )}
                  {preview && !preview.is_transaction && <p className="text-sm text-muted">This is not a transaction ({type}). SENTINEL will not create a record from it.</p>}
                  {result?.transaction && <p className="text-sm">Saved <b>{money(result.transaction.amount)}</b> {result.transaction.direction} · {result.transaction.counterparty} · <b>{result.transaction.category?.name}</b> · {result.transaction.verification_status === 'needs_review' ? <span className="text-warn">needs review</span> : 'auto-verified'}</p>}
                  {preview?.parsed.warnings?.length > 0 && <p className="mt-2 text-xs text-warn">Warnings: {preview.parsed.warnings.join(', ')}</p>}
                </div>
              )
            })()}
          </Panel>

          <Panel title="Review queue" subtitle="Messages SENTINEL wasn't confident about">
            {error && <ErrorNote message={error} retry={reload} />}
            {review.length === 0 ? <EmptyState icon={CheckCircle2} title="Nothing to review" body={<>Low-confidence transactions also appear in <Link to="/transactions?verification=needs_review" className="text-accent">Transactions → Needs review</Link>.</>} /> : (
              <ul className="space-y-2">
                {review.map((e) => (
                  <li key={e.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-warn/20 bg-warn/5 p-3 text-sm">
                    <div className="min-w-0 flex-1"><div>{e.parsed.amount ? money(e.parsed.amount) : 'Amount unknown'} · {e.parsed.direction ?? '?'} · {e.parsed.counterparty ?? 'unknown party'}</div><div className="text-xs text-muted">{dateTime(e.received_at)} · {e.reason}</div></div>
                    {e.parsed.amount && <Button size="sm" icon={CheckCircle2} onClick={async () => { try { await api(`/ingest/events/${e.id}/confirm`, { body: {} }); toast('Transaction created'); bump() } catch (x) { toast((x as Error).message, 'error') } }}>Confirm</Button>}
                    <Button size="sm" variant="ghost" icon={XCircle} onClick={async () => { await api(`/ingest/events/${e.id}/reject`, { method: 'POST' }); toast('Rejected'); bump() }}>Reject</Button>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>

        <div className="space-y-4 lg:col-span-2">
          <Panel title="Automatic capture consent">
            <div className="flex items-start gap-3">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-accent" />
              <div className="flex-1 text-sm text-muted">Allow the SENTINEL Android companion to send bank / UPI notifications it captures on your phone. Off by default. Manual pasting always works.</div>
              <Toggle label="Allow automatic capture" checked={!!settings?.ingestion_consent} onChange={(v) => updateSettings({ ingestion_consent: v }).then(() => toast(v ? 'Automatic capture enabled' : 'Automatic capture disabled'))} />
            </div>
            {settings?.ingestion_consent_at && <p className="mt-2 text-xs text-faint">Consent given {dateTime(settings.ingestion_consent_at)}</p>}
            <ul className="mt-4 space-y-2 text-xs text-muted">
              <li className="flex gap-2"><Info className="h-3.5 w-3.5 shrink-0 text-accent" />Raw message text is never stored — only a fingerprint (for duplicate detection) and the extracted fields.</li>
              <li className="flex gap-2"><Info className="h-3.5 w-3.5 shrink-0 text-accent" />OTPs, promotions, balance enquiries and failed transactions are recognised and ignored.</li>
              <li className="flex gap-2"><Smartphone className="h-3.5 w-3.5 shrink-0 text-accent" />Android uses an explicitly-enabled NotificationListenerService. No accessibility-service tricks, no hidden SMS access. Google Pay / PhonePe have no public API for full history.</li>
            </ul>
          </Panel>
          <Panel title="Recent capture activity">
            {!events?.length ? <EmptyState icon={MessageSquareText} title="No messages processed yet" /> : (
              <ul className="space-y-1.5">
                {events.slice(0, 12).map((e) => (
                  <li key={e.id} className="flex items-center gap-2 text-xs">
                    <span className={cx('h-1.5 w-1.5 rounded-full', e.status === 'created' ? 'bg-good' : e.status === 'duplicate' || e.status === 'needs_review' ? 'bg-warn' : 'bg-faint')} />
                    <span className="w-28 shrink-0 text-muted">{dateTime(e.received_at)}</span>
                    <Badge tone={STATUS_TONE[e.status]}>{e.status}</Badge>
                    <span className="truncate text-muted">{e.message_type}{e.parsed.amount ? ` · ${money(e.parsed.amount)}` : ''}{e.parsed.counterparty ? ` · ${e.parsed.counterparty}` : ''}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
    </div>
  )
}
