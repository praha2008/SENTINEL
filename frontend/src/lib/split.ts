/**
 * Bill-split arithmetic for the transaction form, done in integer paise so
 * floating-point never leaves a share one paisa off. The backend re-validates
 * (shares must sum exactly to the amount), so this is a convenience, not the
 * source of truth.
 */
import { toNum } from './format'

const toPaise = (v: string | number) => Math.round(toNum(v) * 100)
const fromPaise = (p: number) => (p / 100).toFixed(2)

/**
 * Split `amount` equally between the user and `others` people.
 * Everyone else gets the rounded-down share; the user absorbs the leftover
 * paise, so the parts always add up to the exact total.
 */
export function splitEqually(amount: string | number, others: number): { mine: string; each: string } | null {
  const total = toPaise(amount)
  const n = others + 1
  if (total <= 0 || others < 1) return null
  const each = Math.floor(total / n)
  return { mine: fromPaise(total - each * others), each: fromPaise(each) }
}

/** Sum of the user's share plus everyone else's, as a number of rupees. */
export function assigned(myShare: string | number, shares: (string | number)[]): number {
  return (toPaise(myShare) + shares.reduce<number>((s, x) => s + toPaise(x), 0)) / 100
}

/** True when the parts add up to the bill exactly (to the paisa). */
export function isBalanced(amount: string | number, myShare: string | number, shares: (string | number)[]): boolean {
  return toPaise(amount) === toPaise(myShare) + shares.reduce<number>((s, x) => s + toPaise(x), 0)
}
