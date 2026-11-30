import { isoDate } from '../lib/format'
import { Input, Tabs } from './ui'

export type Range = { start: string; end: string; preset: string }

export function presetRange(preset: string, cycleDay = 1): Range {
  const t = new Date()
  const today = isoDate(t)
  const monthStart = (d: Date) => {
    const s = new Date(d.getFullYear(), d.getMonth(), cycleDay)
    return d.getDate() >= cycleDay ? s : new Date(d.getFullYear(), d.getMonth() - 1, cycleDay)
  }
  if (preset === 'week') {
    const s = new Date(t); s.setDate(t.getDate() - ((t.getDay() + 6) % 7))
    return { start: isoDate(s), end: today, preset }
  }
  if (preset === 'last_month') {
    const cur = monthStart(t)
    const prevEnd = new Date(cur); prevEnd.setDate(cur.getDate() - 1)
    return { start: isoDate(monthStart(prevEnd)), end: isoDate(prevEnd), preset }
  }
  if (preset === '3m') {
    const s = monthStart(t); s.setMonth(s.getMonth() - 2)
    return { start: isoDate(s), end: today, preset }
  }
  if (preset === 'year') return { start: `${t.getFullYear()}-01-01`, end: today, preset }
  return { start: isoDate(monthStart(t)), end: today, preset: 'month' }
}

export default function RangePicker({ value, onChange, cycleDay = 1 }: { value: Range; onChange: (r: Range) => void; cycleDay?: number }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Tabs value={value.preset} onChange={(p) => p !== 'custom' && onChange(presetRange(p, cycleDay))}
        options={[{ value: 'week', label: 'Week' }, { value: 'month', label: 'Month' }, { value: 'last_month', label: 'Last month' }, { value: '3m', label: '3 months' }, { value: 'year', label: 'Year' }, { value: 'custom', label: 'Custom' }]} />
      {(
        <div className="flex items-center gap-1">
          <Input type="date" aria-label="Start date" className="h-9 w-[140px] text-xs" value={value.start} max={value.end} onChange={(e) => e.target.value && onChange({ ...value, start: e.target.value, preset: 'custom' })} />
          <span className="text-faint">–</span>
          <Input type="date" aria-label="End date" className="h-9 w-[140px] text-xs" value={value.end} min={value.start} onChange={(e) => e.target.value && onChange({ ...value, end: e.target.value, preset: 'custom' })} />
        </div>
      )}
    </div>
  )
}
