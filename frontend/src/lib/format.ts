/** Money & date formatting. The API sends money as decimal strings ("180.00");
 *  we only convert to number at the display edge. */
const SYMBOLS: Record<string, string> = { INR: '₹', USD: '$', EUR: '€', GBP: '£', JPY: '¥' }

let currentCurrency = 'INR'
export function setCurrency(c: string) {
  currentCurrency = c || 'INR'
}

export function toNum(v: string | number | null | undefined): number {
  if (v === null || v === undefined || v === '') return 0
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : 0
}

/** ₹1,23,456 (Indian grouping for INR). Decimals only when they carry information. */
export function money(v: string | number | null | undefined, opts: { decimals?: boolean; currency?: string; sign?: boolean } = {}): string {
  const currency = opts.currency ?? currentCurrency
  const n = toNum(v)
  const showDec = opts.decimals ?? !Number.isInteger(Math.round(n * 100) / 100)
  const locale = currency === 'INR' ? 'en-IN' : 'en-US'
  const body = Math.abs(n).toLocaleString(locale, {
    minimumFractionDigits: showDec ? 2 : 0,
    maximumFractionDigits: showDec ? 2 : 0,
  })
  const sym = SYMBOLS[currency] ?? currency + ' '
  const sign = n < 0 ? '-' : opts.sign && n > 0 ? '+' : ''
  return `${sign}${sym}${body}`
}

/** Compact axis labels: ₹1.2k, ₹3.4L (lakh) for INR. */
export function moneyCompact(v: number): string {
  const sym = SYMBOLS[currentCurrency] ?? ''
  const a = Math.abs(v)
  if (currentCurrency === 'INR') {
    if (a >= 1e7) return `${sym}${(v / 1e7).toFixed(1)}Cr`
    if (a >= 1e5) return `${sym}${(v / 1e5).toFixed(1)}L`
  }
  if (a >= 1e3) return `${sym}${(v / 1e3).toFixed(a >= 1e4 ? 0 : 1)}k`
  return `${sym}${Math.round(v)}`
}

export function pct(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  return `${(v * 100).toFixed(digits)}%`
}

export function shortDate(iso: string): string {
  const d = new Date(iso.length === 10 ? iso + 'T00:00:00' : iso)
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
}

export function dateTime(iso: string): string {
  const d = new Date(iso)
  return d.toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
}

export function relativeDay(iso: string): string {
  const d = new Date(iso)
  const today = new Date()
  const diff = Math.round((new Date(today.toDateString()).getTime() - new Date(d.toDateString()).getTime()) / 86400000)
  if (diff === 0) return 'Today'
  if (diff === 1) return 'Yesterday'
  if (diff > 1 && diff < 7) return d.toLocaleDateString('en-IN', { weekday: 'long' })
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: diff > 300 ? 'numeric' : undefined })
}

export function isoDate(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

/** Local datetime-input value <-> ISO with offset. */
export function toLocalInput(iso?: string): string {
  const d = iso ? new Date(iso) : new Date()
  const off = d.getTimezoneOffset()
  return new Date(d.getTime() - off * 60000).toISOString().slice(0, 16)
}
export function fromLocalInput(v: string): string {
  return new Date(v).toISOString()
}

export const PURPOSE_LABEL: Record<string, string> = {
  personal: 'Personal', friends: 'Friends', family: 'Family', shared: 'Shared', gift: 'Gift / treat', loan: 'Loan', other: 'Other',
}
export const NATURE_LABEL: Record<string, string> = {
  expense: 'Expense', income: 'Income', refund: 'Refund', reversal: 'Reversal', reimbursement: 'Reimbursement',
  loan_given: 'Loan given', borrowed: 'Borrowed', repayment: 'Repayment', transfer_in: 'Transfer in', transfer_out: 'Transfer out',
}
export const METHOD_LABEL: Record<string, string> = {
  upi: 'UPI', card: 'Card', cash: 'Cash', netbanking: 'Net banking', wallet: 'Wallet', bank_transfer: 'Bank transfer', other: 'Other',
}
