import { ArrowDownLeft, ArrowUpRight, Clock, Users, XCircle } from 'lucide-react'
import { money, NATURE_LABEL, PURPOSE_LABEL, relativeDay, toNum } from '../lib/format'
import type { Transaction } from '../lib/types'
import { Badge, cx, DynIcon } from './ui'

/** Compact transaction card used on the dashboard, person pages and mobile lists. */
export default function TxnRow({ t, onClick }: { t: Transaction; onClick?: () => void }) {
  const credit = t.direction === 'credit'
  const effective = t.my_share && t.splits.length ? t.my_share : null
  return (
    <button onClick={onClick} className="group flex w-full items-center gap-3 rounded-xl px-2 py-2.5 text-left transition hover:bg-raised/50">
      <div className="relative grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-line/10" style={{ background: `${t.category?.color ?? '#64748b'}1f` }}>
        <DynIcon name={t.category?.icon} className="h-4 w-4 text-ink/80" />
        <span className={cx('absolute -bottom-1 -right-1 grid h-4 w-4 place-items-center rounded-full border border-bg', credit ? 'bg-good' : 'bg-crimson')}>
          {credit ? <ArrowDownLeft className="h-2.5 w-2.5 text-bg" /> : <ArrowUpRight className="h-2.5 w-2.5 text-bg" />}
        </span>
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-sm font-medium text-ink">{t.counterparty || t.description || 'Transaction'}</span>
          {t.status === 'pending' && <Clock className="h-3.5 w-3.5 text-warn" aria-label="Pending" />}
          {t.status === 'failed' && <XCircle className="h-3.5 w-3.5 text-bad" aria-label="Failed" />}
        </div>
        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted">
          <span>{relativeDay(t.occurred_at)}</span>
          <span className="text-faint">·</span>
          <span>{t.category?.name ?? 'Uncategorised'}</span>
          {t.purpose !== 'personal' && t.nature === 'expense' && <Badge tone="crimson" className="py-0">{PURPOSE_LABEL[t.purpose]}</Badge>}
          {t.nature !== 'expense' && t.nature !== 'income' && <Badge tone="accent" className="py-0">{NATURE_LABEL[t.nature]}</Badge>}
          {t.verification_status === 'needs_review' && <Badge tone="warn" className="py-0">Review</Badge>}
        </div>
      </div>
      <div className="text-right">
        <div className={cx('num text-sm font-semibold', credit ? 'text-good' : 'text-ink', t.status !== 'success' && 'line-through opacity-60')}>
          {credit ? '+' : '−'}{money(t.amount)}
        </div>
        {effective && <div className="flex items-center justify-end gap-1 text-[11px] text-muted"><Users className="h-3 w-3" />my share {money(effective)}</div>}
        {!effective && t.paid_by_person_id && <div className="text-[11px] text-muted">paid by friend</div>}
        {!effective && !t.paid_by_person_id && toNum(t.amount) > 0 && t.person && <div className="text-[11px] text-muted">{t.person.name}</div>}
      </div>
    </button>
  )
}
