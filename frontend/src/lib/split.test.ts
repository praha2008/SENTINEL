import { describe, expect, it } from 'vitest'
import { assigned, isBalanced, splitEqually } from './split'

describe('splitEqually', () => {
  it('splits an even bill exactly', () => {
    expect(splitEqually('600', 2)).toEqual({ mine: '200.00', each: '200.00' })
  })
  it('gives the leftover paise to the user so parts always sum to the total', () => {
    const r = splitEqually('100', 2)! // 33.33 + 33.33 + 33.34
    expect(r).toEqual({ mine: '33.34', each: '33.33' })
    expect(isBalanced('100', r.mine, [r.each, r.each])).toBe(true)
  })
  it('avoids floating-point drift on awkward amounts', () => {
    const r = splitEqually('0.10', 2)!
    expect(isBalanced('0.10', r.mine, [r.each, r.each])).toBe(true)
  })
  it('refuses nonsense input', () => {
    expect(splitEqually('0', 2)).toBeNull()
    expect(splitEqually('500', 0)).toBeNull()
  })
})

describe('isBalanced / assigned', () => {
  it('compares to the paisa', () => {
    expect(isBalanced('600', '200', ['200', '200'])).toBe(true)
    expect(isBalanced('600', '200', ['200', '199.99'])).toBe(false)
    expect(assigned('0.1', ['0.2'])).toBe(0.3) // not 0.30000000000000004
  })
})
