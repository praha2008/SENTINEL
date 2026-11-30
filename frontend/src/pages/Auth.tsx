import { motion } from 'framer-motion'
import { ArrowRight, CheckCircle2, Fingerprint, MailCheck, Radar, ShieldCheck, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Logo } from '../components/layout/Logo'
import { Button, Field, Input } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'

type Mode = 'login' | 'register' | 'forgot' | 'reset'

export default function AuthPage({ mode }: { mode: Mode }) {
  const { login, register, startDemo } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<'form' | 'demo' | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setBusy('form')
    try {
      if (mode === 'login') await login(email, password)
      else await register(email, password, name)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(null)
    }
  }
  async function demo() {
    setError(null)
    setBusy('demo')
    try {
      await startDemo()
    } catch (err) {
      setError((err as Error).message)
      setBusy(null)
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden overflow-hidden border-r border-line/10 lg:block">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_40%,rgb(var(--accent)/0.12),transparent_55%)]" />
        <div className="relative flex h-full flex-col justify-between p-12">
          <Logo />
          <div>
            <motion.div initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.8 }} className="relative mb-10 h-56 w-56">
              {[0, 1, 2].map((i) => (
                <motion.div key={i} className="absolute rounded-full border border-accent/25" style={{ inset: i * 28 }}
                  animate={{ rotate: i % 2 ? -360 : 360 }} transition={{ duration: 40 + i * 15, repeat: Infinity, ease: 'linear' }}>
                  <span className="absolute -top-1 left-1/2 h-2 w-2 rounded-full bg-accent shadow-glow" />
                </motion.div>
              ))}
              <div className="absolute inset-[84px] grid place-items-center rounded-full border border-crimson/40 bg-crimson/10"><Radar className="h-6 w-6 text-crimson" /></div>
            </motion.div>
            <h1 className="max-w-md text-4xl font-semibold leading-tight">Know where your money goes.<br /><span className="text-accent">Control where it goes next.</span></h1>
            <p className="mt-4 max-w-md text-muted">SENTINEL reads your bank messages, separates what you spend on yourself from what you spend on others, and tells you exactly how much is safe to spend today.</p>
            <ul className="mt-8 space-y-3 text-sm text-muted">
              {[[Fingerprint, 'Deterministic SMS parsing — never guesses amounts'], [Sparkles, 'Insights computed from your real records'], [ShieldCheck, 'Your data is isolated, exportable and deletable']].map(([I, t]: any) => (
                <li key={t} className="flex items-center gap-3"><I className="h-4 w-4 text-accent" />{t}</li>
              ))}
            </ul>
          </div>
          <p className="text-xs text-faint">© SENTINEL · Personal finance command centre</p>
        </div>
      </div>
      <div className="flex items-center justify-center p-6">
        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="w-full max-w-sm">
          <div className="mb-8 lg:hidden"><Logo /></div>
          {mode === 'forgot' ? <ForgotForm /> : mode === 'reset' ? <ResetForm /> : (<>
            <h2 className="text-2xl font-semibold">{mode === 'login' ? 'Welcome back' : 'Create your account'}</h2>
            <p className="mt-1 text-sm text-muted">{mode === 'login' ? 'Sign in to your command centre.' : 'Takes 30 seconds. No bank credentials required.'}</p>
            <form onSubmit={submit} className="mt-6 space-y-4">
              {mode === 'register' && <Field label="Full name"><Input required value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" /></Field>}
              <Field label="Email"><Input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></Field>
              <Field label="Password" hint={mode === 'register' ? 'At least 8 characters, mixing letters and numbers' : undefined}>
                <Input required type="password" minLength={mode === 'register' ? 8 : 1} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} />
              </Field>
              {mode === 'login' && <div className="-mt-2 text-right"><Link to="/forgot-password" className="text-xs text-accent hover:underline">Forgot password?</Link></div>}
              {error && <p className="rounded-xl border border-bad/30 bg-bad/10 px-3 py-2 text-sm text-bad" role="alert">{error}</p>}
              <Button type="submit" variant="primary" className="w-full" loading={busy === 'form'}>{mode === 'login' ? 'Sign in' : 'Create account'} <ArrowRight className="h-4 w-4" /></Button>
            </form>
            <div className="my-6 flex items-center gap-3 text-xs text-faint"><span className="h-px flex-1 bg-line/10" />or<span className="h-px flex-1 bg-line/10" /></div>
            <Button className="w-full" onClick={demo} loading={busy === 'demo'} icon={Sparkles}>Explore the live demo</Button>
            <p className="mt-2 text-center text-[11px] text-faint">Creates a private demo account filled with fictional student data.</p>
            <p className="mt-8 text-center text-sm text-muted">
              {mode === 'login' ? <>New to SENTINEL? <Link to="/register" className="text-accent hover:underline">Create an account</Link></> : <>Already have an account? <Link to="/" className="text-accent hover:underline">Sign in</Link></>}
            </p>
          </>)}
        </motion.div>
      </div>
    </div>
  )
}

const errorBox = 'rounded-xl border border-bad/30 bg-bad/10 px-3 py-2 text-sm text-bad'

function ForgotForm() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      const r = await api<{ message: string }>('/auth/forgot-password', { body: { email } })
      setSent(r.message)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (sent) {
    return (
      <div className="space-y-4">
        <MailCheck className="h-10 w-10 text-good" />
        <h2 className="text-2xl font-semibold">Check your email</h2>
        <p className="text-sm text-muted">{sent}</p>
        <p className="text-sm text-muted">The link expires in 30 minutes.</p>
        <Link to="/" className="inline-block text-sm text-accent hover:underline">Back to sign in</Link>
      </div>
    )
  }
  return (
    <>
      <h2 className="text-2xl font-semibold">Forgot your password?</h2>
      <p className="mt-1 text-sm text-muted">Enter the email you signed up with. We'll send you a link to choose a new password.</p>
      <form onSubmit={submit} className="mt-6 space-y-4">
        <Field label="Email"><Input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" autoFocus /></Field>
        {error && <p className={errorBox} role="alert">{error}</p>}
        <Button type="submit" variant="primary" className="w-full" loading={busy}>Send reset link <ArrowRight className="h-4 w-4" /></Button>
      </form>
      <p className="mt-8 text-center text-sm text-muted">Remembered it? <Link to="/" className="text-accent hover:underline">Sign in</Link></p>
    </>
  )
}

function ResetForm() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const token = params.get('token') ?? ''
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    if (password !== confirm) return setError("The two passwords don't match.")
    setBusy(true)
    try {
      await api('/auth/reset-password', { body: { token, password } })
      setDone(true)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (!token) {
    return (
      <div className="space-y-4">
        <h2 className="text-2xl font-semibold">Link incomplete</h2>
        <p className="text-sm text-muted">This reset link is missing its code. Open the link from the email again, or ask for a new one.</p>
        <Link to="/forgot-password" className="inline-block text-sm text-accent hover:underline">Send a new link</Link>
      </div>
    )
  }
  if (done) {
    return (
      <div className="space-y-4">
        <CheckCircle2 className="h-10 w-10 text-good" />
        <h2 className="text-2xl font-semibold">Password changed</h2>
        <p className="text-sm text-muted">For your safety, every device that was signed in has been signed out. Sign in with your new password.</p>
        <Button variant="primary" onClick={() => navigate('/', { replace: true })}>Sign in <ArrowRight className="h-4 w-4" /></Button>
      </div>
    )
  }
  return (
    <>
      <h2 className="text-2xl font-semibold">Choose a new password</h2>
      <p className="mt-1 text-sm text-muted">At least 8 characters, mixing letters and numbers.</p>
      <form onSubmit={submit} className="mt-6 space-y-4">
        <Field label="New password"><Input required type="password" minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" autoFocus /></Field>
        <Field label="Type it again"><Input required type="password" minLength={8} value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" /></Field>
        {error && <p className={errorBox} role="alert">{error}</p>}
        {error?.includes('expired') && <Link to="/forgot-password" className="block text-sm text-accent hover:underline">Send a new link</Link>}
        <Button type="submit" variant="primary" className="w-full" loading={busy}>Save new password</Button>
      </form>
    </>
  )
}
