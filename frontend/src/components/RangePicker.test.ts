import { afterEach, describe, expect, it, vi } from 'vitest'
import { presetRange } from './RangePicker'

afterEach(() => vi.useRealTimers())
const at = (iso: string) => { vi.useFakeTimers(); vi.setSystemTime(new Date(iso + 'T10:00:00')) }

describe('presetRange', () => {
  it('month starts on the 1st by default', () => {
    at('2026-11-30')
    expect(presetRange('month')).toEqual({ start: '2026-11-01', end: '2026-11-30', preset: 'month' })
  })
  it('respects a custom budget cycle day (e.g. allowance arrives on the 25th)', () => {
    at('2026-11-10')
    expect(presetRange('month', 25).start).toBe('2026-10-25')
    at('2026-11-26')
    expect(presetRange('month', 25).start).toBe('2026-11-25')
  })
  it('last month is a closed range ending the day before this period', () => {
    at('2026-03-15')
    expect(presetRange('last_month')).toEqual({ start: '2026-02-01', end: '2026-02-28', preset: 'last_month' })
  })
  it('week starts on Monday', () => {
    at('2026-11-29') // a Sunday
    expect(presetRange('week').start).toBe('2026-11-23')
  })
  it('3 months covers the current and two previous periods', () => {
    at('2026-11-30')
    expect(presetRange('3m').start).toBe('2026-09-01')
  })
})
