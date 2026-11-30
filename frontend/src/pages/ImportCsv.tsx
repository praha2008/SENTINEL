import { CheckCircle2, FileSpreadsheet, FileUp, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { Badge, Button, cx, Field, PageHeader, Panel, Select, Stat } from '../components/ui'
import { api } from '../lib/api'
import { useData } from '../lib/data'
import { money } from '../lib/format'
import { useApi } from '../lib/hooks'
import { useToast } from '../lib/toast'
import type { Account } from '../lib/types'

const FIELDS: [string, string][] = [['date', 'Date *'], ['amount', 'Amount (signed)'], ['debit', 'Debit / withdrawal'], ['credit', 'Credit / deposit'], ['type', 'Dr/Cr type'], ['description', 'Description / narration'], ['counterparty', 'Merchant / payee'], ['reference', 'Reference no.'], ['category', 'Category'], ['time', 'Time'], ['notes', 'Notes']]
const DATE_FORMATS = [['', 'Auto-detect'], ['%d/%m/%Y', 'DD/MM/YYYY'], ['%d-%m-%Y', 'DD-MM-YYYY'], ['%Y-%m-%d', 'YYYY-MM-DD'], ['%m/%d/%Y', 'MM/DD/YYYY (US)'], ['%d-%b-%Y', 'DD-Mon-YYYY']]

interface Report { total_rows: number; valid: number; imported: number; duplicates: number; failed: number; headers: string[]; mapping: Record<string, string | null>; rows: { row: number; status: string; reason?: string | null; date?: string; amount?: string; direction?: string; description?: string; counterparty?: string | null; category?: string }[] }

export default function ImportCsv() {
  const { bump } = useData()
  const toast = useToast()
  const { data: accounts } = useApi<Account[]>('/accounts')
  const fileRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [mapping, setMapping] = useState<Record<string, string | null>>({})
  const [accountId, setAccountId] = useState('')
  const [dateFormat, setDateFormat] = useState('')
  const [preview, setPreview] = useState<Report | null>(null)
  const [done, setDone] = useState<Report | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function form(f: File, m?: Record<string, string | null>) {
    const fd = new FormData()
    fd.append('file', f)
    if (m) fd.append('mapping', JSON.stringify(m))
    if (accountId) fd.append('account_id', accountId)
    if (dateFormat) fd.append('date_format', dateFormat)
    return fd
  }
  async function runPreview(f: File, m?: Record<string, string | null>) {
    setBusy(true); setError(null); setDone(null)
    try {
      const r = await api<Report>('/transactions/import/preview', { form: form(f, m) })
      setPreview(r); setMapping(r.mapping)
    } catch (e) {
      setError((e as Error).message); setPreview(null)
      const det = (e as any).details
      if (det?.headers) setPreview({ total_rows: 0, valid: 0, imported: 0, duplicates: 0, failed: 0, headers: det.headers, mapping: det.mapping, rows: [] })
      if (det?.mapping) setMapping(det.mapping)
    } finally { setBusy(false) }
  }
  async function commit() {
    if (!file) return
    setBusy(true); setError(null)
    try {
      const r = await api<Report>('/transactions/import/commit', { form: form(file, mapping) })
      setDone(r); setPreview(null); bump()
      toast(`Imported ${r.imported} transactions${r.duplicates ? ` · ${r.duplicates} duplicates skipped` : ''}`)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  return (
    <div>
      <PageHeader title="Import CSV" subtitle="Bring in historical bank statements. Preview, map columns, skip duplicates." />
      <div className="grid gap-4 lg:grid-cols-3">
        <Panel hud title="1 · Choose a file" className="lg:col-span-1">
          <button onClick={() => fileRef.current?.click()} className="flex w-full flex-col items-center gap-2 rounded-2xl border border-dashed border-line/25 bg-bg/40 px-4 py-8 text-center transition hover:border-accent/50">
            <FileUp className="h-7 w-7 text-accent" />
            <span className="text-sm font-medium">{file ? file.name : 'Select a CSV statement'}</span>
            <span className="text-xs text-muted">Max 2 MB · 5,000 rows</span>
          </button>
          <input ref={fileRef} type="file" accept=".csv,text/csv" className="hidden" aria-label="CSV file" onChange={(e) => { const f = e.target.files?.[0]; if (f) { setFile(f); runPreview(f) } }} />
          <div className="mt-4 space-y-3">
            <Field label="Import into account"><Select value={accountId} onChange={(e) => setAccountId(e.target.value)}><option value="">Default account</option>{accounts?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</Select></Field>
            <Field label="Date format"><Select value={dateFormat} onChange={(e) => setDateFormat(e.target.value)}>{DATE_FORMATS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field>
          </div>
          <a className="mt-4 inline-flex items-center gap-1 text-xs text-accent hover:underline" download="sentinel-sample.csv"
            href={`data:text/csv;charset=utf-8,${encodeURIComponent('Date,Description,Debit,Credit,Reference\n01/11/2026,UPI/DAD/dad@oksbi/Pocket money,,3000,433500000001\n02/11/2026,UPI/SWIGGY/swiggy@icici,240,,433500000002\n03/11/2026,UPI/RAHUL/rahul@okaxis/chai,60,,433500000003\n')}`}>
            <FileSpreadsheet className="h-3.5 w-3.5" />Download a sample CSV
          </a>
        </Panel>

        <Panel title="2 · Map columns" subtitle="Auto-detected; adjust if needed" className="lg:col-span-2">
          {!preview && !error && !done && <p className="text-sm text-muted">Choose a file to see its columns.</p>}
          {error && <p className="mb-3 rounded-xl border border-bad/30 bg-bad/10 px-3 py-2 text-sm text-bad">{error}</p>}
          {preview && (
            <>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {FIELDS.map(([k, label]) => (
                  <Field key={k} label={label}>
                    <Select value={mapping[k] ?? ''} onChange={(e) => setMapping({ ...mapping, [k]: e.target.value || null })}>
                      <option value="">— not mapped —</option>
                      {preview.headers.map((h) => <option key={h} value={h}>{h}</option>)}
                    </Select>
                  </Field>
                ))}
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button icon={Upload} loading={busy} onClick={() => file && runPreview(file, mapping)}>Re-run preview</Button>
                <Button variant="primary" icon={CheckCircle2} disabled={!preview.valid || busy} onClick={commit}>Import {preview.valid} transactions</Button>
              </div>
            </>
          )}
        </Panel>
      </div>

      {(preview || done) && (
        <Panel title={done ? 'Import summary' : '3 · Preview'} className="mt-4">
          {(() => {
            const r = (done ?? preview)!
            return (
              <>
                <div className="mb-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
                  <Stat label="Rows" value={r.total_rows} />
                  <Stat label={done ? 'Imported' : 'Ready'} value={done ? r.imported : r.valid} tone="good" />
                  <Stat label="Duplicates" value={r.duplicates} tone={r.duplicates ? 'warn' : 'default'} />
                  <Stat label="Failed" value={r.failed} tone={r.failed ? 'bad' : 'default'} />
                </div>
                {r.rows.length > 0 && (
                  <div className="max-h-[420px] overflow-auto">
                    <table className="w-full text-sm">
                      <thead className="sticky top-0 bg-surface text-left text-xs text-muted"><tr><th className="px-2 py-2">Row</th><th className="px-2">Status</th><th className="px-2">Date</th><th className="px-2">Description</th><th className="px-2 text-right">Amount</th><th className="px-2">Note</th></tr></thead>
                      <tbody>
                        {r.rows.map((row) => (
                          <tr key={row.row} className="table-row">
                            <td className="num px-2 py-1.5 text-muted">{row.row}</td>
                            <td className="px-2"><Badge tone={row.status === 'ok' ? 'good' : row.status === 'duplicate' ? 'warn' : 'bad'}>{row.status}</Badge></td>
                            <td className="whitespace-nowrap px-2">{row.date ?? '—'}</td>
                            <td className="max-w-[280px] truncate px-2">{row.counterparty ?? row.description ?? ''}</td>
                            <td className={cx('num whitespace-nowrap px-2 text-right', row.direction === 'credit' && 'text-good')}>{row.amount ? `${row.direction === 'credit' ? '+' : '−'}${money(row.amount)}` : '—'}</td>
                            <td className="px-2 text-xs text-muted">{row.reason ?? row.category ?? ''}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {done && r.rows.length === 0 && <p className="text-sm text-good">All rows imported cleanly.</p>}
              </>
            )
          })()}
        </Panel>
      )}
    </div>
  )
}
