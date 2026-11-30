import { afterEach, describe, expect, it } from 'vitest'
import { money, moneyCompact, pct, setCurrency, toNum } from './format'

afterEach(() => setCurrency('INR'))

describe('toNum', () => {
  it('parses decimal strings from the API and tolerates junk', () => {
    expect(toNum('180.50')).toBe(180.5)
    expect(toNum(null)).toBe(0)
    expect(toNum('')).toBe(0)
    expect(toNum('abc')).toBe(0)
  })
})

describe('money', () => {
  it('uses Indian digit grouping for INR', () => {
    expect(money('123456')).toBe('₹1,23,456')
    expect(money(10000000)).toBe('₹1,00,00,000')
  })
  it('only shows paise when they carry information', () => {
    expect(money('3000.00')).toBe('₹3,000')
    expect(money('59.50')).toBe('₹59.50')
    expect(money(5, { decimals: true })).toBe('₹5.00')
  })
  it('puts the sign before the symbol', () => {
    expect(money(-95)).toBe('-₹95')
    expect(money(3000, { sign: true })).toBe('+₹3,000')
    expect(money(0, { sign: true })).toBe('₹0')
  })
  it('follows the configured currency', () => {
    setCurrency('USD')
    expect(money(1234567)).toBe('$1,234,567')
  })
})

describe('moneyCompact', () => {
  it('uses lakh and crore for INR axis labels', () => {
    expect(moneyCompact(950)).toBe('₹950')
    expect(moneyCompact(1600)).toBe('₹1.6k')
    expect(moneyCompact(250000)).toBe('₹2.5L')
    expect(moneyCompact(31000000)).toBe('₹3.1Cr')
  })
})

describe('pct', () => {
  it('formats ratios and guards against missing values', () => {
    expect(pct(0.473)).toBe('47%')
    expect(pct(0.4734, 1)).toBe('47.3%')
    expect(pct(null)).toBe('—')
    expect(pct(Infinity)).toBe('—')
  })
})
