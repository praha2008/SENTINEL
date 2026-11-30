import { HandCoins, HeartHandshake, Receipt, Users } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { SocialMonthly, SplitDonut } from '../components/charts'
import RangePicker, { presetRange } from '../components/RangePicker'
import { Badge, cx, EmptyState, ErrorNote, PageHeader, Panel, Skeleton, Stat } from '../components/ui'
import { useAuth } from '../lib/auth'
import { useData } from '../lib/data'
import { money, pct, PURPOSE_LABEL, toNum } from '../lib/format'
import { useApi } from '../lib/hooks'

interface SocialData {
  social_total: string; personal_total: string; net_spending: string; social_share: number | null
  by_purpose: { purpose: string; spent: string; count: number }[]; fronted_for_others: string; loans_given: string
  reimbursements_received: string; outstanding_owed_to_me: string; outstanding_i_owe: string
  people: { id: string; name: string; relationship: string; spent_for: string; received_from: string; lent: string; balance: string; count: number; average: string }[]
  monthly: { label: string; personal: string; social: string; income: string; spending: string }[]
}

export default function Social() {
  const { settings } = useAuth()
  const { version } = useData()
  const [range, setRange] = useState(presetRange('month', settings?.budget_cycle_start_day))
  const { data: d, error, reload } = useApi<SocialData>(`/analytics/social?start=${range.start}&end=${range.end}`, [version])

  return (
    <div>
      <PageHeader title="Social Spending" subtitle="What you spend on yourself vs. on the people around you" actions={<RangePicker value={range} onChange={setRange} cycleDay={settings?.budget_cycle_start_day} />} />
      {error && <ErrorNote message={error} retry={reload} />}
      {!d ? <div className="grid gap-4 md:grid-cols-3"><Skeleton className="h-48" /><Skeleton className="h-48" /><Skeleton className="h-48" /></div> : (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-3">
            <Panel hud className="lg:col-span-2">
              <div className="flex flex-col items-center gap-6 sm:flex-row">
                <SplitDonut a={toNum(d.personal_total)} b={toNum(d.social_total)} size={170} />
                <div className="grid flex-1 grid-cols-2 gap-5">
                  <Stat label="Spent on others" value={money(d.social_total)} tone="accent" sub={d.social_share !== null ? `${pct(d.social_share)} of your spending` : 'no spending yet'} icon={HeartHandshake} />
                  <Stat label="Spent on yourself" value={money(d.personal_total)} sub="personal & other" icon={Users} />
                  <Stat label="Reimbursed to you" value={money(d.reimbursements_received)} tone="good" sub="not counted as income" icon={HandCoins} />
                  <Stat label="Still owed to you" value={money(d.outstanding_owed_to_me)} tone={toNum(d.outstanding_owed_to_me) > 0 ? 'warn' : 'default'} sub={`you owe ${money(d.outstanding_i_owe)}`} icon={Receipt} />
                </div>
              </div>
              <p className="mt-5 rounded-xl border border-line/10 bg-bg/40 p-3 text-xs leading-relaxed text-muted">
                <strong className="text-ink">How this is counted:</strong> gifts and treats are spending with nothing expected back. For shared bills only <em>your share</em> is spending — the {money(d.fronted_for_others)} you fronted for others this period is a receivable. Loans ({money(d.loans_given)}) are tracked as money owed, and reimbursements reduce what people owe rather than counting as income.
              </p>
            </Panel>
            <Panel title="By purpose">
              {d.by_purpose.length ? (
                <ul className="space-y-3">
                  {d.by_purpose.map((p) => {
                    const max = Math.max(...d.by_purpose.map((x) => toNum(x.spent)), 1)
                    return (
                      <li key={p.purpose}>
                        <div className="mb-1 flex justify-between text-sm"><span>{PURPOSE_LABEL[p.purpose] ?? p.purpose}</span><span className="num"><b>{money(p.spent)}</b> <span className="text-muted">· {p.count}</span></span></div>
                        <div className="h-1.5 rounded-full bg-line/10"><div className={cx('h-full rounded-full', ['personal', 'other'].includes(p.purpose) ? 'bg-[var(--series-1)]' : 'bg-[var(--series-2)]')} style={{ width: `${(toNum(p.spent) / max) * 100}%` }} /></div>
                      </li>
                    )
                  })}
                </ul>
              ) : <EmptyState title="No spending in this range" />}
            </Panel>
          </div>

          <div className="grid gap-4 lg:grid-cols-5">
            <Panel title="Spending by person" subtitle="Who your money goes to" className="lg:col-span-3">
              {d.people.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="text-left text-xs text-muted"><tr className="border-b border-line/10">
                      <th className="py-2 pr-3 font-medium">Person</th><th className="px-3 py-2 text-right font-medium">Spent on</th><th className="px-3 py-2 text-right font-medium">Txns</th><th className="px-3 py-2 text-right font-medium">Avg</th><th className="px-3 py-2 text-right font-medium">Received</th><th className="py-2 pl-3 text-right font-medium">Balance</th>
                    </tr></thead>
                    <tbody>
                      {d.people.map((p) => (
                        <tr key={p.id} className="table-row">
                          <td className="py-2.5 pr-3"><Link to={`/people/${p.id}`} className="font-medium hover:text-accent">{p.name}</Link> <span className="text-[11px] text-faint">{p.relationship}</span></td>
                          <td className="num px-3 text-right font-semibold">{money(p.spent_for)}</td>
                          <td className="num px-3 text-right text-muted">{p.count}</td>
                          <td className="num px-3 text-right text-muted">{money(p.average)}</td>
                          <td className="num px-3 text-right text-good">{money(p.received_from)}</td>
                          <td className="num pl-3 text-right">{toNum(p.balance) > 0 ? <Badge tone="good">owes you {money(p.balance)}</Badge> : toNum(p.balance) < 0 ? <Badge tone="warn">you owe {money(-toNum(p.balance))}</Badge> : <span className="text-faint">settled</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <EmptyState icon={Users} title="No people tracked yet" body="Link transactions to people (or add them on the People page) to see who you spend on." />}
            </Panel>
            <Panel title="Monthly comparison" subtitle="Personal vs on others, last 6 months" className="lg:col-span-2">
              <SocialMonthly data={d.monthly} height={260} />
            </Panel>
          </div>
        </div>
      )}
    </div>
  )
}
