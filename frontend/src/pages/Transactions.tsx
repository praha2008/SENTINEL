import { ArrowDownUp, CheckCheck, ChevronLeft, ChevronRight, Download, Filter, Plus, Search, Tag, Trash2, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import TransactionForm from '../components/TransactionForm'
import TxnRow from '../components/TxnRow'
import { Badge, Button, ConfirmButton, cx, DynIcon, EmptyState, ErrorNote, Input, PageHeader, Panel, Select, Skeleton } from '../components/ui'
import { api, download, qs } from '../lib/api'
import { useData } from '../lib/data'
import { dateTime, METHOD_LABEL, money, NATURE_LABEL, PURPOSE_LABEL } from '../lib/format'
import { useApi, useDebounced } from '../lib/hooks'
import { useToast } from '../lib/toast'
import type { Category, Page, Person, Transaction } from '../lib/types'

const EMPTY = { q: '', start: '', end: '', category_id: '', direction: '', payment_method: '', person_id: '', purpose: '', verification: '', status: '' }

export default function Transactions() {
  const { version, bump, openNewTxn } = useData()
  const toast = useToast()
  const [params] = useSearchParams()
  const [filters, setFilters] = useState({ ...EMPTY, verification: params.get('verification') ?? '' })
  const [showFilters, setShowFilters] = useState(!!params.get('verification'))
  const [page, setPage] = useState(1)
  const [sort, setSort] = useState<{ by: string; order: 'asc' | 'desc' }>({ by: 'date', order: 'desc' })
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [editing, setEditing] = useState<Transaction | null>(null)
  const [bulkCat, setBulkCat] = useState('')
  const [bulkTag, setBulkTag] = useState('')
  const q = useDebounced(filters.q, 300)
  const query = useMemo(() => qs({ ...filters, q, page, page_size: 25, sort: sort.by, order: sort.order }), [filters, q, page, sort])
  const { data, error, loading, reload } = useApi<Page<Transaction>>(`/transactions${query}`, [version])
  const { data: cats } = useApi<Category[]>('/categories')
  const { data: people } = useApi<Person[]>('/people')

  useEffect(() => { setPage(1) }, [filters, q, sort])
  // Home-screen shortcut "Add transaction" opens /transactions?new=1
  useEffect(() => { if (params.get('new') === '1') openNewTxn() }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setSelected(new Set()) }, [data])

  const set = (k: string, v: string) => setFilters((f) => ({ ...f, [k]: v }))
  const active = Object.entries(filters).filter(([k, v]) => v && k !== 'q').length
  const allSelected = !!data?.items.length && data.items.every((t) => selected.has(t.id))
  const toggle = (id: string) => setSelected((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })
  const sortBy = (by: string) => setSort((s) => ({ by, order: s.by === by && s.order === 'desc' ? 'asc' : 'desc' }))

  async function bulk(action: string, extra: Record<string, unknown> = {}) {
    try {
      const r = await api<{ affected: number }>('/transactions/bulk', { body: { ids: [...selected], action, ...extra } })
      toast(`${r.affected} transaction${r.affected === 1 ? '' : 's'} updated`)
      bump()
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  const SortHead = ({ by, children, className }: { by: string; children: React.ReactNode; className?: string }) => (
    <th className={cx('px-3 py-2 font-medium', className)}>
      <button onClick={() => sortBy(by)} className={cx('inline-flex items-center gap-1 hover:text-ink', sort.by === by && 'text-accent')}>
        {children}<ArrowDownUp className="h-3 w-3" />
      </button>
    </th>
  )

  return (
    <div>
      <PageHeader title="Transactions" subtitle={data ? `${data.total.toLocaleString('en-IN')} transactions` : 'Loading…'}
        actions={<>
          <Button icon={Download} onClick={() => download(`/transactions/export.csv${qs({ ...filters, q })}`, 'sentinel-transactions.csv').catch((e) => toast(e.message, 'error'))}>Export CSV</Button>
          <Button variant="primary" icon={Plus} onClick={() => openNewTxn()}>Add</Button>
        </>} />

      <Panel className="mb-4 p-3">
        <div className="flex flex-col gap-2 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
            <Input placeholder="Search merchant, person, UPI ID, notes, reference…" value={filters.q} onChange={(e) => set('q', e.target.value)} className="pl-9" aria-label="Search transactions" />
          </div>
          <div className="flex gap-2">
            <Button icon={Filter} onClick={() => setShowFilters((s) => !s)} className={cx(active > 0 && 'border-accent/50 text-accent')}>Filters{active > 0 && ` · ${active}`}</Button>
            {active > 0 && <Button variant="ghost" icon={X} onClick={() => setFilters({ ...EMPTY, q: filters.q })}>Clear</Button>}
          </div>
        </div>
        {showFilters && (
          <div className="mt-3 grid grid-cols-2 gap-2 border-t border-line/10 pt-3 md:grid-cols-4 xl:grid-cols-8">
            <Input type="date" aria-label="From date" value={filters.start} onChange={(e) => set('start', e.target.value)} />
            <Input type="date" aria-label="To date" value={filters.end} onChange={(e) => set('end', e.target.value)} />
            <Select aria-label="Category" value={filters.category_id} onChange={(e) => set('category_id', e.target.value)}><option value="">All categories</option>{cats?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>
            <Select aria-label="Direction" value={filters.direction} onChange={(e) => set('direction', e.target.value)}><option value="">Debit & credit</option><option value="debit">Debits</option><option value="credit">Credits</option></Select>
            <Select aria-label="Payment method" value={filters.payment_method} onChange={(e) => set('payment_method', e.target.value)}><option value="">All methods</option>{Object.entries(METHOD_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
            <Select aria-label="Person" value={filters.person_id} onChange={(e) => set('person_id', e.target.value)}><option value="">Any person</option>{people?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select>
            <Select aria-label="Purpose" value={filters.purpose} onChange={(e) => set('purpose', e.target.value)}><option value="">Any purpose</option>{Object.entries(PURPOSE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
            <Select aria-label="Review status" value={filters.verification} onChange={(e) => set('verification', e.target.value)}><option value="">Any status</option><option value="needs_review">Needs review</option><option value="auto">Auto-classified</option><option value="verified">Verified</option></Select>
          </div>
        )}
      </Panel>

      {selected.size > 0 && (
        <Panel className="sticky top-[72px] z-10 mb-4 flex flex-wrap items-center gap-2 border-accent/30 p-3">
          <span className="text-sm"><strong>{selected.size}</strong> selected</span>
          <Select aria-label="Bulk category" className="h-8 w-44 text-xs" value={bulkCat} onChange={(e) => setBulkCat(e.target.value)}><option value="">Set category…</option>{cats?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>
          <Button size="sm" disabled={!bulkCat} onClick={() => bulk('categorize', { category_id: bulkCat })}>Apply</Button>
          <Select aria-label="Bulk purpose" className="h-8 w-36 text-xs" defaultValue="" onChange={(e) => e.target.value && bulk('set_purpose', { purpose: e.target.value })}><option value="">Set purpose…</option>{Object.entries(PURPOSE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
          <Button size="sm" icon={CheckCheck} onClick={() => bulk('verify')}>Mark verified</Button>
          <Input aria-label="Tag to add" placeholder="tag" className="h-8 w-24 text-xs" value={bulkTag} onChange={(e) => setBulkTag(e.target.value)} />
          <Button size="sm" icon={Tag} disabled={!bulkTag.trim()} onClick={() => { bulk('add_tag', { tag: bulkTag.trim() }); setBulkTag('') }}>Tag</Button>
          <ConfirmButton size="sm" variant="danger" icon={Trash2} onConfirm={() => bulk('delete')} label={`Delete ${selected.size}?`}>Delete</ConfirmButton>
          <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())}>Cancel</Button>
        </Panel>
      )}

      {error && <ErrorNote message={error} retry={reload} />}

      <Panel className="p-0">
        {!data && loading ? (
          <div className="space-y-2 p-4">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-12" />)}</div>
        ) : data && data.items.length === 0 ? (
          <EmptyState title={active || filters.q ? 'No matching transactions' : 'No transactions yet'} body={active || filters.q ? 'Try clearing a filter.' : 'Add one manually, paste a bank SMS or import a CSV.'} />
        ) : data ? (
          <>
            {/* Desktop table */}
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full text-sm">
                <thead className="border-b border-line/10 text-left text-xs text-muted">
                  <tr>
                    <th className="w-10 px-3 py-2"><input type="checkbox" aria-label="Select all" checked={allSelected} onChange={() => setSelected(allSelected ? new Set() : new Set(data.items.map((t) => t.id)))} className="accent-[rgb(var(--accent))]" /></th>
                    <SortHead by="date">Date</SortHead>
                    <SortHead by="counterparty">Merchant / person</SortHead>
                    <th className="px-3 py-2 font-medium">Category</th>
                    <th className="px-3 py-2 font-medium">Purpose</th>
                    <th className="px-3 py-2 font-medium">Method</th>
                    <th className="px-3 py-2 font-medium">Source</th>
                    <SortHead by="amount" className="text-right">Amount</SortHead>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((t) => (
                    <tr key={t.id} className={cx('table-row cursor-pointer', selected.has(t.id) && 'bg-accent/5')} onClick={() => setEditing(t)}>
                      <td className="px-3 py-2.5" onClick={(e) => e.stopPropagation()}><input type="checkbox" aria-label="Select transaction" checked={selected.has(t.id)} onChange={() => toggle(t.id)} className="accent-[rgb(var(--accent))]" /></td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-muted">{dateTime(t.occurred_at)}</td>
                      <td className="max-w-[260px] px-3 py-2.5">
                        <div className="truncate font-medium text-ink">{t.counterparty || t.description || '—'}</div>
                        <div className="truncate text-[11px] text-faint">{t.upi_id || t.description || ''}</div>
                      </td>
                      <td className="px-3 py-2.5">
                        <span className="inline-flex items-center gap-1.5"><DynIcon name={t.category?.icon} className="h-3.5 w-3.5" />{t.category?.name ?? '—'}</span>
                        {t.verification_status === 'needs_review' && <Badge tone="warn" className="ml-2">Review</Badge>}
                      </td>
                      <td className="px-3 py-2.5 text-muted">
                        {t.nature === 'expense' ? PURPOSE_LABEL[t.purpose] : <Badge tone="accent">{NATURE_LABEL[t.nature]}</Badge>}
                        {t.person && <span className="ml-1 text-faint">· {t.person.name}</span>}
                      </td>
                      <td className="px-3 py-2.5 text-muted">{METHOD_LABEL[t.payment_method]}</td>
                      <td className="px-3 py-2.5"><Badge>{t.source.replace('_', ' ')}</Badge></td>
                      <td className={cx('num whitespace-nowrap px-3 py-2.5 text-right font-semibold', t.direction === 'credit' ? 'text-good' : 'text-ink', t.status !== 'success' && 'line-through opacity-60')}>
                        {t.direction === 'credit' ? '+' : '−'}{money(t.amount)}
                        {t.splits.length > 0 && <div className="text-[11px] font-normal text-muted">mine {money(t.my_share)}</div>}
                        {t.status !== 'success' && <div className="text-[11px] font-normal no-underline text-warn">{t.status}</div>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {/* Mobile cards */}
            <div className="p-2 md:hidden">{data.items.map((t) => <TxnRow key={t.id} t={t} onClick={() => setEditing(t)} />)}</div>
            <div className="flex items-center justify-between border-t border-line/10 px-4 py-3 text-xs text-muted">
              <span>Page {data.page} of {data.pages}</span>
              <div className="flex gap-1">
                <Button size="sm" variant="ghost" icon={ChevronLeft} disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</Button>
                <Button size="sm" variant="ghost" disabled={page >= data.pages} onClick={() => setPage((p) => p + 1)}>Next <ChevronRight className="h-4 w-4" /></Button>
              </div>
            </div>
          </>
        ) : null}
      </Panel>
      <TransactionForm open={!!editing} txn={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); bump() }} />
    </div>
  )
}
