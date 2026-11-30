import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, onUnauthorized, refreshSession, setAccessToken } from './api'
import { setCurrency } from './format'
import type { Settings, User } from './types'

interface AuthState {
  user: User | null
  settings: Settings | null
  ready: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, fullName: string) => Promise<void>
  startDemo: () => Promise<void>
  logout: () => Promise<void>
  refreshSettings: () => Promise<void>
  updateSettings: (patch: Partial<Settings>) => Promise<void>
}

const Ctx = createContext<AuthState | null>(null)

// A non-secret hint that a refresh cookie probably exists, so a first-time visitor
// doesn't fire a refresh request that is certain to 401. The cookie itself stays httpOnly.
const HINT = 'sentinel-session'
function hint(on?: boolean): boolean {
  try {
    if (on === true) localStorage.setItem(HINT, '1')
    else if (on === false) localStorage.removeItem(HINT)
    return localStorage.getItem(HINT) === '1'
  } catch {
    return true // storage unavailable: just try the refresh
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [settings, setSettings] = useState<Settings | null>(null)
  const [ready, setReady] = useState(false)

  const applySettings = (s: Settings) => {
    setSettings(s)
    setCurrency(s.currency)
    document.documentElement.dataset.theme = s.theme
    try {
      localStorage.setItem('sentinel-theme', s.theme)
    } catch {
      /* storage may be unavailable */
    }
  }

  const refreshSettings = useCallback(async () => {
    applySettings(await api<Settings>('/settings'))
  }, [])

  const accept = useCallback(
    async (data: { access_token: string; user: User }) => {
      setAccessToken(data.access_token)
      setUser(data.user)
      hint(true)
      await refreshSettings()
    },
    [refreshSettings],
  )

  // Restore a session from the httpOnly refresh cookie on page load.
  useEffect(() => {
    onUnauthorized(() => {
      setAccessToken(null)
      setUser(null)
      hint(false)
    })
    if (!hint()) {
      setReady(true)
      return
    }
    refreshSession()
      .then(async (d) => {
        if (d) await accept(d)
        else hint(false)
      })
      .catch(() => undefined)
      .finally(() => setReady(true))
  }, [accept])

  const value = useMemo<AuthState>(
    () => ({
      user,
      settings,
      ready,
      login: async (email, password) => accept(await api('/auth/login', { body: { email, password } })),
      register: async (email, password, full_name) =>
        accept(await api('/auth/register', { body: { email, password, full_name } })),
      startDemo: async () => accept(await api('/auth/demo', { method: 'POST' })),
      logout: async () => {
        await api('/auth/logout', { method: 'POST' }).catch(() => undefined)
        setAccessToken(null)
        setUser(null)
        setSettings(null)
        hint(false)
      },
      refreshSettings,
      updateSettings: async (patch) => applySettings(await api<Settings>('/settings', { method: 'PATCH', body: patch })),
    }),
    [user, settings, ready, accept, refreshSettings],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useAuth must be used inside AuthProvider')
  return c
}
