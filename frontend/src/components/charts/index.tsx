/**
 * Themed chart wrappers (Recharts). Conventions, applied everywhere:
 * - Series colors come from CSS vars (--series-1..3), validated for colour-blind
 *   separation and contrast on the dark surface. Income/personal = series-1,
 *   spending/social = series-2. Colour follows the entity, never the rank.
 * - One y-axis per chart, recessive grid, thin marks, rounded bar ends.
 * - Every chart has a hover tooltip; ≥2 series always have a legend.
 */
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { money, moneyCompact, shortDate, toNum } from '../../lib/format'

const S1 = 'var(--series-1)'
const S2 = 'var(--series-2)'
// Respect the OS "reduce motion" setting: charts render in their final state.
const ANIMATE = typeof window === 'undefined' || !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
const AXIS = { stroke: 'rgb(var(--faint))', fontSize: 11, tickLine: false, axisLine: false } as const

function TooltipBox({ active, payload, label, labelFormat }: any) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-xl border border-line/20 bg-surface/95 px-3 py-2 text-xs shadow-panel backdrop-blur">
      {label !== undefined && <div className="mb-1 text-muted">{labelFormat ? labelFormat(label) : label}</div>}
      {payload.map((p: any) => (
        <div key={p.dataKey ?? p.name} className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full" style={{ background: p.color ?? p.payload?.fill }} />
          <span className="text-muted">{p.name}</span>
          <span className="num ml-auto pl-3 font-semibold text-ink">{money(p.value)}</span>
        </div>
      ))}
    </div>
  )
}

function LegendRow({ payload }: any) {
  return (
    <div className="mt-2 flex flex-wrap justify-center gap-4 text-xs text-muted">
      {payload?.map((p: any) => (
        <span key={p.value} className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: p.color }} />{p.value}</span>
      ))}
    </div>
  )
}

export function SpendTrend({ data, height = 200, dateFormat = shortDate }: { data: { bucket: string; spending: string }[]; height?: number; dateFormat?: (s: string) => string }) {
  const rows = data.map((d) => ({ bucket: d.bucket, Spending: toNum(d.spending) }))
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={rows} margin={{ top: 8, right: 4, left: -8, bottom: 0 }}>
        <defs>
          <linearGradient id="spendFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="rgb(var(--accent))" stopOpacity={0.28} />
            <stop offset="100%" stopColor="rgb(var(--accent))" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke="rgb(var(--line) / 0.07)" />
        <XAxis dataKey="bucket" tickFormatter={dateFormat} {...AXIS} minTickGap={24} />
        <YAxis tickFormatter={moneyCompact} {...AXIS} width={52} />
        <Tooltip content={<TooltipBox labelFormat={dateFormat} />} cursor={{ stroke: 'rgb(var(--accent) / 0.4)', strokeDasharray: '3 3' }} />
        <Area type="monotone" dataKey="Spending" stroke="rgb(var(--accent))" strokeWidth={2} fill="url(#spendFill)" activeDot={{ r: 4, strokeWidth: 2, stroke: 'rgb(var(--surface))' }} isAnimationActive={ANIMATE} animationDuration={700} />
      </AreaChart>
    </ResponsiveContainer>
  )
}

export function IncomeVsExpense({ data, height = 220 }: { data: { label: string; income: string; spending: string }[]; height?: number }) {
  const rows = data.map((d) => ({ label: d.label.split(' ')[0], Income: toNum(d.income), Spending: toNum(d.spending) }))
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} margin={{ top: 8, right: 4, left: -8, bottom: 0 }} barGap={2} barCategoryGap="28%">
        <CartesianGrid vertical={false} stroke="rgb(var(--line) / 0.07)" />
        <XAxis dataKey="label" {...AXIS} />
        <YAxis tickFormatter={moneyCompact} {...AXIS} width={52} />
        <Tooltip content={<TooltipBox />} cursor={{ fill: 'rgb(var(--line) / 0.05)' }} />
        <Legend content={<LegendRow />} />
        <Bar dataKey="Income" fill={S1} radius={[4, 4, 0, 0]} maxBarSize={22} isAnimationActive={ANIMATE} animationDuration={700} />
        <Bar dataKey="Spending" fill={S2} radius={[4, 4, 0, 0]} maxBarSize={22} isAnimationActive={ANIMATE} animationDuration={700} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function SocialMonthly({ data, height = 220 }: { data: { label: string; personal: string; social: string }[]; height?: number }) {
  const rows = data.map((d) => ({ label: d.label.split(' ')[0], Personal: toNum(d.personal), Social: toNum(d.social) }))
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} margin={{ top: 8, right: 4, left: -8, bottom: 0 }} barCategoryGap="32%">
        <CartesianGrid vertical={false} stroke="rgb(var(--line) / 0.07)" />
        <XAxis dataKey="label" {...AXIS} />
        <YAxis tickFormatter={moneyCompact} {...AXIS} width={52} />
        <Tooltip content={<TooltipBox />} cursor={{ fill: 'rgb(var(--line) / 0.05)' }} />
        <Legend content={<LegendRow />} />
        <Bar dataKey="Personal" stackId="a" isAnimationActive={ANIMATE} fill={S1} maxBarSize={28} stroke="rgb(var(--surface))" strokeWidth={2} />
        <Bar dataKey="Social" stackId="a" isAnimationActive={ANIMATE} fill={S2} radius={[4, 4, 0, 0]} maxBarSize={28} stroke="rgb(var(--surface))" strokeWidth={2} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function SplitDonut({ a, b, labels = ['Personal', 'On others'], size = 150 }: { a: number; b: number; labels?: [string, string]; size?: number }) {
  const total = a + b
  const rows = total > 0 ? [{ name: labels[0], value: a }, { name: labels[1], value: b }] : [{ name: 'No spending', value: 1 }]
  return (
    <div className="relative" style={{ width: size, height: size }}>
      <PieChart width={size} height={size}>
        <Pie data={rows} dataKey="value" innerRadius="70%" outerRadius="100%" paddingAngle={total > 0 && a > 0 && b > 0 ? 3 : 0} stroke="none" startAngle={90} endAngle={-270} isAnimationActive={ANIMATE}>
          {rows.map((r, i) => <Cell key={r.name} fill={total > 0 ? (i === 0 ? S1 : S2) : 'rgb(var(--line) / 0.1)'} />)}
        </Pie>
        {total > 0 && <Tooltip content={<TooltipBox />} />}
      </PieChart>
      <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
        <div>
          <div className="num text-xl font-semibold text-ink">{total > 0 ? `${Math.round((b / total) * 100)}%` : '—'}</div>
          <div className="text-[10px] uppercase tracking-wider text-muted">{labels[1]}</div>
        </div>
      </div>
    </div>
  )
}

export function SimpleBars({ data, height = 200, valueKey = 'value', labelKey = 'label', name = 'Spending' }: { data: Record<string, any>[]; height?: number; valueKey?: string; labelKey?: string; name?: string }) {
  const rows = data.map((d) => ({ label: d[labelKey], [name]: toNum(d[valueKey]) }))
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} margin={{ top: 8, right: 4, left: -8, bottom: 0 }} barCategoryGap="30%">
        <CartesianGrid vertical={false} stroke="rgb(var(--line) / 0.07)" />
        <XAxis dataKey="label" {...AXIS} />
        <YAxis tickFormatter={moneyCompact} {...AXIS} width={52} />
        <Tooltip content={<TooltipBox />} cursor={{ fill: 'rgb(var(--line) / 0.05)' }} />
        <Bar dataKey={name} fill="rgb(var(--accent))" radius={[4, 4, 0, 0]} maxBarSize={26} isAnimationActive={ANIMATE} animationDuration={700} />
      </BarChart>
    </ResponsiveContainer>
  )
}

/** Category magnitude as labelled horizontal bars (no legend needed: every bar is named). */
export function CategoryList({ data, limit = 6 }: { data: { name: string; spent: string; share: number; color: string; count: number }[]; limit?: number }) {
  const rows = data.filter((d) => toNum(d.spent) > 0)
  const top = rows.slice(0, limit)
  const rest = rows.slice(limit)
  if (rest.length) {
    top.push({ name: `Other (${rest.length})`, spent: String(rest.reduce((s, r) => s + toNum(r.spent), 0)), share: rest.reduce((s, r) => s + r.share, 0), color: '#64748b', count: rest.reduce((s, r) => s + r.count, 0) })
  }
  const max = Math.max(...top.map((r) => toNum(r.spent)), 1)
  return (
    <ul className="space-y-3">
      {top.map((r) => (
        <li key={r.name} className="group" title={`${r.count} transactions`}>
          <div className="mb-1 flex items-center justify-between text-sm">
            <span className="flex items-center gap-2 text-ink"><span className="h-2 w-2 rounded-full" style={{ background: r.color }} />{r.name}</span>
            <span className="num text-muted"><span className="font-semibold text-ink">{money(r.spent)}</span> · {Math.round(r.share * 100)}%</span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-line/10">
            <div className="h-full rounded-full bg-accent/80 transition-all duration-700 group-hover:bg-accent" style={{ width: `${(toNum(r.spent) / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  )
}
