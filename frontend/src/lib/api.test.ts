import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, onUnauthorized, qs, setAccessToken } from './api'

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

let fetchMock: ReturnType<typeof vi.fn>
beforeEach(() => {
  fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken('old-token')
})
afterEach(() => vi.unstubAllGlobals())

describe('api()', () => {
  it('sends the in-memory access token as a Bearer header', async () => {
    fetchMock.mockResolvedValueOnce(json(200, { ok: true }))
    await api('/dashboard')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/dashboard')
    expect(init.headers.Authorization).toBe('Bearer old-token')
  })

  it('refreshes ONCE for concurrent 401s, then retries each request with the new token', async () => {
    fetchMock.mockImplementation(async (url: string, init: RequestInit) => {
      if (url === '/api/auth/refresh') return json(200, { access_token: 'new-token', user: { id: '1' } })
      const auth = (init.headers as Record<string, string>).Authorization
      return auth === 'Bearer new-token' ? json(200, { url }) : json(401, { error: { code: 'unauthorized', message: 'expired' } })
    })
    const [a, b] = await Promise.all([api('/a'), api('/b')])
    expect(a).toEqual({ url: '/api/a' })
    expect(b).toEqual({ url: '/api/b' })
    expect(fetchMock.mock.calls.filter(([u]) => u === '/api/auth/refresh')).toHaveLength(1)
  })

  it('signals a lost session when the refresh is rejected', async () => {
    const lost = vi.fn()
    onUnauthorized(lost)
    fetchMock.mockImplementation(async (url: string) =>
      url === '/api/auth/refresh' ? json(401, {}) : json(401, { error: { message: 'expired' } }))
    await expect(api('/dashboard')).rejects.toBeInstanceOf(ApiError)
    expect(lost).toHaveBeenCalledOnce()
  })

  it('turns the backend error shape into a readable ApiError', async () => {
    fetchMock.mockResolvedValueOnce(json(422, {
      error: { code: 'validation_failed', message: 'Invalid request', details: [{ loc: ['body', 'amount'], msg: 'Value error, amount must be positive' }] },
    }))
    const err = await api('/transactions', { body: {} }).catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(422)
    expect(err.message).toBe('amount must be positive (amount)')
  })
})

describe('qs()', () => {
  it('drops empty values', () => {
    expect(qs({ q: 'pizza', page: 2, category: '', person: undefined })).toBe('?q=pizza&page=2')
    expect(qs({})).toBe('')
  })
})
