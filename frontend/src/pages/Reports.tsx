import { Download } from 'lucide-react'
import { useState } from 'react'
import { CategoryList, SimpleBars, SpendTrend } from '../components/charts'
import RangePicker, { presetRange } from '../components/RangePicker'
import { Button, EmptyState, ErrorNote, PageHeader, Panel, Skeleton, Stat } from '../components/ui'
import { download } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useData } from '../lib/data'
import { money, pct, shortDate, toNum } from '../lib/format'
import { useApi } from '../lib/hooks'
import { useToast } from '../lib/toast'
import type { CategorySpend, SeriesPoint, Summary } from '../lib/types'

interface Report {
  start: string; end: string; granularity: string; summary: Summary; series: SeriesPoint[]; categories: CategorySpend[]
  merchants: { name: string; spent: string; count: number }[]; people: { id: string; name: string; spent: string; count: number }[]
  weekday: { day: string; total: string; avg: string; count: number }[]; budget_performance: { label: string; spent: string; budget: string | null; income: string }[]
}

function Ranked({ rows }: { rows: { name: string; spent: string; count: number }[] }) {
  if (!rows.length) return <EmptyState title="Nothing in this range" />
  const max = Math.max(...rows.map((r) => toNum(r.spent)), 1)
  return (
    <ol className="space-y-2">
      {rows.map((r, i) => (
        <li key={r.name} className="flex items-center gap-3 text-sm">
          <span className="num w-5 text-right text-xs text-faint">{i + 1}</span>
          <div className="min-w-0 flex-1">
            <div className="flex justify-between"><span className="truncate">{r.name}</span><span className="num font-semibold">{money(r.spent)}</span></div>
            <div className="mt-1 h-1 rounded-full bg-line/10"><div className="h-full rounded-full bg-accent/70" style={{ width: `${(toNum(r.spent) / max) * 100}%` }} /></div>
          </div>
          <span className="w-10 text-right text-xs text-muted">{r.count}×</span>
        </li>
      ))}
    </ol>
  )
}

export default function Reports() {
  const { settings } = useAuth()
  const { version } = useData()
  const toast = useToast()
  const [range, setRange] = useState(presetRange('3m', settings?.budget_cycle_start_day))
  const { data: r, error, reload } = useApi<Report>(`/analytics/report?start=${range.start}&end=${range.end}`, [version])
  const fmt = r?.granularity === 'month' ? (s: string) => new Date(s).toLocaleDateString('en-IN', { month: 'short' }) : shortDate

  return (
    <div>
      <PageHeader title="Reports" subtitle="Analytics over any date range"
        actions={<><RangePicker value={range} onChange={setRange} cycleDay={settings?.budget_cycle_start_day} /><Button icon={Download} onClick={() => download(`/reports/export.csv?start=${range.start}&end=${range.end}`, `sentinel-report-${range.start}-${range.end}.csv`).catch((e) => toast(e.message, 'error'))}>CSV report</Button></>} />
      {error && <ErrorNote message={error} retry={reload} />}
      {!r ? <Skeleton className="h-96" /> : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-6">
            {[
              ['Income', money(r.summary.income), 'good'], ['Net spending', money(r.summary.net_spending), 'default'],
              ['Savings', money(r.summary.savings), toNum(r.summary.savings) < 0 ? 'bad' : 'accent'], ['Savings rate', pct(r.summary.savings_rate), 'default'],
              ['Avg transaction', money(r.summary.avg_expense), 'default'], ['Transactions', String(r.summary.transaction_count), 'default'],
            ].map(([l, v, t]) => <Panel key={l} className="p-4"><Stat label={l} value={v} tone={t as any} /></Panel>)}
          </div>
          <Panel title={`Spending by ${r.granularity}`} subtitle={`${shortDate(r.start)} – ${shortDate(r.end)} · ${money(r.summary.avg_daily_spend)} per day on average`}>
            <SpendTrend data={r.series} height={240} dateFormat={fmt} />
          </Panel>
          <div className="grid gap-4 lg:grid-cols-3">
            <Panel title="Category distribution"><CategoryList data={r.categories} limit={8} /></Panel>
            <Panel title="Top merchants"><Ranked rows={r.merchants} /></Panel>
            <Panel title="Top people"><Ranked rows={r.people} /></Panel>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Spending frequency by weekday" subtitle="Average spend per calendar day"><SimpleBars data={r.weekday.map((w) => ({ label: w.day, value: w.avg }))} name="Avg spend" /></Panel>
            <Panel title="Budget performance" subtitle="Overall budget, last 6 budget months">
              <ul className="space-y-3">
                {r.budget_performance.map((b) => {
                  const ratio = b.budget ? toNum(b.spent) / Math.max(toNum(b.budget), 1) : 0
                  return (
                    <li key={b.label}>
                      <div className="mb-1 flex justify-between text-sm"><span>{b.label}</span><span className="num">{money(b.spent)}{b.budget && <span className="text-muted"> / {money(b.budget)}</span>}</span></div>
                      <div className="h-1.5 rounded-full bg-line/10"><div className={`h-full rounded-full ${ratio > 1 ? 'bg-bad' : ratio > 0.85 ? 'bg-warn' : 'bg-good'}`} style={{ width: `${Math.min(ratio, 1) * 100}%` }} /></div>
                    </li>
                  )
                })}
              </ul>
            </Panel>
          </div>
          <Panel title="Social vs personal" className="p-4">
            <div className="grid grid-cols-3 gap-4"><Stat label="On others" value={money(r.summary.social_spending)} tone="accent" /><Stat label="Personal" value={money(r.summary.personal_spending)} /><Stat label="Share on others" value={pct(r.summary.social_share)} /></div>
          </Panel>
        </div>
      )}
    </div>
  )
}
