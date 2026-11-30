/**
 * Thin fetch wrapper.
 * - Access token lives in memory only (not localStorage) to limit XSS blast radius.
 * - Refresh token is an httpOnly cookie set by the API; on a 401 we call
 *   /auth/refresh once (deduplicated across concurrent requests) and retry.
 */
import type { User } from './types'

let accessToken: string | null = null
let refreshing: Promise<boolean> | null = null
let onAuthLost: (() => void) | null = null

export class ApiError extends Error {
  status: number
  details: unknown
  constructor(status: number, message: string, details?: unknown) {
    super(message)
    this.status = status
    this.details = details
  }
}

export function setAccessToken(t: string | null) {
  accessToken = t
}
export function onUnauthorized(cb: () => void) {
  onAuthLost = cb
}

export async function refreshSession(): Promise<{ access_token: string; user: User } | null> {
  const r = await fetch('/api/auth/refresh', { method: 'POST', credentials: 'same-origin' })
  if (!r.ok) return null
  const data = await r.json()
  accessToken = data.access_token
  return data
}

async function tryRefresh(): Promise<boolean> {
  if (!refreshing) {
    // Every request that 401s while this is in flight awaits the same promise,
    // so N concurrent failures cause exactly one refresh (important with rotation:
    // a second refresh would present an already-rotated token and trip reuse detection).
    refreshing = refreshSession()
      .then((d) => !!d)
      .catch(() => false)
      .finally(() => {
        refreshing = null
      })
  }
  return refreshing
}

type Opts = { method?: string; body?: unknown; form?: FormData; raw?: boolean; retry?: boolean }

export async function api<T = any>(path: string, opts: Opts = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`
  let body: BodyInit | undefined
  if (opts.form) body = opts.form
  else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(opts.body)
  }
  const res = await fetch(`/api${path}`, { method: opts.method ?? (body ? 'POST' : 'GET'), headers, body, credentials: 'same-origin' })
  if (res.status === 401 && !path.startsWith('/auth/')) {
    if (opts.retry !== false && (await tryRefresh())) return api<T>(path, { ...opts, retry: false })
    onAuthLost?.() // refresh failed, or the retried request was still rejected
  }
  if (!res.ok) {
    let message = `Request failed (${res.status})`
    let details: unknown
    try {
      const j = await res.json()
      message = j?.error?.message ?? message
      details = j?.error?.details
      if (Array.isArray(details) && details.length && j?.error?.code === 'validation_failed') {
        const first = details[0] as { loc?: string[]; msg?: string }
        message = `${first.msg ?? message}${first.loc ? ` (${first.loc.filter((x) => x !== 'body').join('.')})` : ''}`.replace('Value error, ', '')
      }
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message, details)
  }
  if (res.status === 204) return undefined as T
  if (opts.raw) return res as unknown as T
  return res.json()
}

/** Download an authenticated file (CSV/JSON) through a blob URL. */
export async function download(path: string, filename: string) {
  const res = await api<Response>(path, { raw: true })
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function qs(params: Record<string, unknown>): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') p.set(k, String(v))
  }
  const s = p.toString()
  return s ? `?${s}` : ''
}
