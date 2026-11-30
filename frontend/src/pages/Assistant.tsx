import { motion } from 'framer-motion'
import { Bot, Database, Send, User } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Button, cx, Input, PageHeader, Panel } from '../components/ui'
import { api } from '../lib/api'

interface Msg { role: 'user' | 'assistant'; text: string; sources?: string[]; intent?: string }
const STARTERS = ['How much did I spend this month?', 'How much did I spend on others?', 'Can I afford to spend ₹500 today?', 'Which category consumes most of my money?', 'Compare my food expenditure this month and last month', 'How much money do I have available until month-end?', 'Who owes me money?', 'How much did I spend on Rahul this month?']

export default function Assistant() {
  const [msgs, setMsgs] = useState<Msg[]>([{ role: 'assistant', text: "Ask me about your own money. I answer only from your SENTINEL records — every figure comes from a database query, nothing is estimated by an AI model." }])
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) }, [msgs])

  async function ask(question: string) {
    if (!question.trim() || busy) return
    setMsgs((m) => [...m, { role: 'user', text: question }])
    setQ('')
    setBusy(true)
    try {
      const r = await api<{ answer: string; sources: string[]; intent: string }>('/assistant/ask', { body: { question } })
      setMsgs((m) => [...m, { role: 'assistant', text: r.answer, sources: r.sources, intent: r.intent }])
    } catch (e) {
      setMsgs((m) => [...m, { role: 'assistant', text: `Sorry — ${(e as Error).message}` }])
    } finally { setBusy(false) }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Financial Assistant" subtitle="Deterministic answers from your records. Works fully offline from any AI service." />
      <Panel hud className="flex min-h-[60vh] flex-col p-0">
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {msgs.map((m, i) => (
            <motion.div key={i} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className={cx('flex gap-3', m.role === 'user' && 'flex-row-reverse')}>
              <div className={cx('grid h-8 w-8 shrink-0 place-items-center rounded-full', m.role === 'user' ? 'bg-raised' : 'border border-accent/40 bg-accent/10')}>
                {m.role === 'user' ? <User className="h-4 w-4 text-muted" /> : <Bot className="h-4 w-4 text-accent" />}
              </div>
              <div className={cx('max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed', m.role === 'user' ? 'bg-accent/15 text-ink' : 'border border-line/10 bg-bg/50')}>
                {m.text}
                {m.sources && m.sources.length > 0 && <div className="mt-2 flex items-center gap-1.5 text-[11px] text-faint"><Database className="h-3 w-3" />Source: {m.sources.join(', ')}</div>}
              </div>
            </motion.div>
          ))}
          {busy && <div className="flex gap-1 pl-11">{[0, 1, 2].map((i) => <span key={i} className="h-1.5 w-1.5 animate-pulseDot rounded-full bg-accent" style={{ animationDelay: `${i * 0.2}s` }} />)}</div>}
          <div ref={end} />
        </div>
        <div className="border-t border-line/10 p-4">
          <div className="mb-3 flex flex-wrap gap-1.5">
            {STARTERS.map((s) => <button key={s} onClick={() => ask(s)} className="chip border-line/15 bg-raised/40 text-muted hover:border-accent/40 hover:text-ink">{s}</button>)}
          </div>
          <form onSubmit={(e) => { e.preventDefault(); ask(q) }} className="flex gap-2">
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask about your spending…" aria-label="Question" maxLength={300} />
            <Button variant="primary" icon={Send} disabled={!q.trim()} loading={busy} aria-label="Ask">Ask</Button>
          </form>
        </div>
      </Panel>
    </div>
  )
}
