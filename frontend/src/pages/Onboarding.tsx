import { motion } from 'framer-motion'
import { Rocket } from 'lucide-react'
import { useState } from 'react'
import { Logo } from '../components/layout/Logo'
import { Button, Field, Input, Select } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'

/** First-run setup. Income / budget / balance are entered by the user — nothing is assumed. */
export default function Onboarding() {
  const { refreshSettings, user, logout } = useAuth()
  const [f, setF] = useState({ monthly_income: '', monthly_budget: '', current_balance: '', emergency_reserve: '0', budget_cycle_start_day: '1', account_name: 'Primary account', currency: 'INR' })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const set = (k: string, v: string) => setF((x) => ({ ...x, [k]: v }))

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api('/onboarding', { body: { ...f, budget_cycle_start_day: Number(f.budget_cycle_start_day), monthly_budget: f.monthly_budget || f.monthly_income } })
      await refreshSettings()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const num = (k: string) => ({ inputMode: 'decimal' as const, value: (f as any)[k], onChange: (e: React.ChangeEvent<HTMLInputElement>) => set(k, e.target.value.replace(/[^\d.-]/g, '')) })

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <motion.form onSubmit={submit} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="panel panel-hud w-full max-w-xl p-6 sm:p-8">
        <Logo />
        <h1 className="mt-6 text-2xl font-semibold">Calibrate your command centre, {user?.full_name.split(' ')[0]}</h1>
        <p className="mt-1 text-sm text-muted">These numbers drive your safe-to-spend and budget alerts. You can change them any time in Settings.</p>
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <Field label="Monthly income / allowance" hint="Pocket money, stipend or salary"><Input required placeholder="e.g. 3000" {...num('monthly_income')} /></Field>
          <Field label="Monthly spending budget" hint="Defaults to your income"><Input placeholder="e.g. 2700" {...num('monthly_budget')} /></Field>
          <Field label="Money you have right now" hint="Current balance across your account"><Input required placeholder="e.g. 1200" {...num('current_balance')} /></Field>
          <Field label="Emergency reserve" hint="Kept aside, never counted as spendable"><Input {...num('emergency_reserve')} /></Field>
          <Field label="Budget month starts on day"><Select value={f.budget_cycle_start_day} onChange={(e) => set('budget_cycle_start_day', e.target.value)}>{Array.from({ length: 28 }, (_, i) => <option key={i + 1}>{i + 1}</option>)}</Select></Field>
          <Field label="Currency"><Select value={f.currency} onChange={(e) => set('currency', e.target.value)}>{['INR', 'USD', 'EUR', 'GBP'].map((c) => <option key={c}>{c}</option>)}</Select></Field>
        </div>
        {error && <p className="mt-4 rounded-xl border border-bad/30 bg-bad/10 px-3 py-2 text-sm text-bad">{error}</p>}
        <div className="mt-6 flex items-center justify-between">
          <Button type="button" variant="ghost" onClick={logout}>Sign out</Button>
          <Button type="submit" variant="primary" loading={busy} icon={Rocket}>Launch SENTINEL</Button>
        </div>
      </motion.form>
    </div>
  )
}
