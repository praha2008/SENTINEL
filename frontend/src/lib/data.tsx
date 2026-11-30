import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'

/** A global "data version": any successful write bumps it, and pages pass it as
 *  a dependency to useApi so every visible number refreshes after a change. */
interface DataCtx { version: number; bump: () => void; openNewTxn: (preset?: Record<string, unknown>) => void; registerOpener: (fn: (p?: Record<string, unknown>) => void) => void }
const Ctx = createContext<DataCtx | null>(null)
let opener: ((p?: Record<string, unknown>) => void) | null = null

export function DataProvider({ children }: { children: ReactNode }) {
  const [version, setVersion] = useState(0)
  const bump = useCallback(() => setVersion((v) => v + 1), [])
  const openNewTxn = useCallback((p?: Record<string, unknown>) => opener?.(p), [])
  const registerOpener = useCallback((fn: (p?: Record<string, unknown>) => void) => {
    opener = fn
  }, [])
  return <Ctx.Provider value={{ version, bump, openNewTxn, registerOpener }}>{children}</Ctx.Provider>
}
export function useData() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useData outside provider')
  return c
}
