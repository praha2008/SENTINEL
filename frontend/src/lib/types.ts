export type Money = string

export interface User { id: string; email: string; full_name: string; is_demo: boolean; created_at: string }
export interface CategoryBrief { id: string; slug: string; name: string; icon: string; color: string }
export interface Category extends CategoryBrief { is_system: boolean; is_archived: boolean; parent_id: string | null }
export interface PersonBrief { id: string; name: string; relationship_type: string }
export interface Split { person_id: string; share_amount: Money; person: PersonBrief }

export interface Transaction {
  id: string; amount: Money; direction: 'debit' | 'credit'; nature: string; status: string; occurred_at: string
  counterparty: string | null; upi_id: string | null; payment_method: string; account_id: string | null
  category_id: string | null; category: CategoryBrief | null; subcategory: string | null; description: string | null
  reference_number: string | null; source: string; notes: string | null; tags: string[]; confidence: string
  verification_status: string; purpose: string; person_id: string | null; person: PersonBrief | null
  my_share: Money | null; paid_by_person_id: string | null; related_transaction_id: string | null
  reported_balance: Money | null; splits: Split[]; is_demo: boolean; created_at: string
}
export interface Page<T> { items: T[]; total: number; page: number; page_size: number; pages: number }

export interface Account {
  id: string; name: string; kind: string; institution: string | null; account_mask: string | null
  opening_balance: Money; opening_date: string; is_default: boolean; is_archived: boolean; balance: Money | null
  last_reported_balance: Money | null; last_reported_at: string | null
}
export interface Person {
  id: string; name: string; relationship_type: string; phone: string | null; email: string | null; upi_id: string | null
  notes: string | null; is_archived: boolean; spent_for: Money; received_from: Money; lent: Money; balance: Money
  transaction_count: number; last_activity: string | null
}
export interface Settings {
  currency: string; locale: string; timezone: string; expected_monthly_income: Money; budget_cycle_start_day: number
  emergency_reserve: Money; reserve_goal_savings: boolean; small_txn_threshold: Money; theme: 'jarvis' | 'spider'
  ingestion_consent: boolean; ingestion_consent_at: string | null; onboarded: boolean
}
export interface Insight { id: string; severity: 'positive' | 'info' | 'warning' | 'critical'; title: string; message: string; metric: string | null; icon: string }
export interface Alert { id: string; severity: string; message: string }

export interface SafeToSpend {
  period_start: string; period_end: string; days_total: number; days_elapsed: number; days_remaining: number
  current_funds: Money; reserved_commitments: Money; emergency_reserve: Money; earmarked_goals: Money; available: Money
  budget_amount: Money | null; effective_budget: Money | null; spent_this_period: Money; budget_remaining: Money | null
  budget_utilization: number | null; daily_allowance_cash: Money; daily_allowance_budget: Money | null
  daily_allowance: Money; weekly_allowance: Money; daily_burn_rate: Money; projected_period_spend: Money
  projected_end_balance: Money; pace_status: string; expected_spend_by_now: Money | null; warnings: string[]
  upcoming_commitments: Upcoming[]; planned_expenses: { name: string; amount: Money; due_date: string | null }[]
}
export interface Upcoming { id: string; name: string; amount: Money; due_date: string; direction: string; kind: string; overdue: boolean; category: string | null }
export interface CategorySpend { category_id: string | null; name: string; color: string; icon: string; slug: string | null; spent: Money; count: number; share: number }
export interface Summary {
  start: string; end: string; days: number; income: Money; gross_expense: Money; refunds: Money; net_spending: Money
  savings: Money; savings_rate: number | null; social_spending: Money; personal_spending: Money; social_share: number | null
  loans_given: Money; reimbursements: Money; transaction_count: number; expense_count: number; avg_expense: Money; avg_daily_spend: Money
}
export interface SeriesPoint { bucket: string; spending: Money; income: Money; count: number }
export interface MonthRow { period_start: string; label: string; social: Money; personal: Money; income: Money; spending: Money }

export interface Dashboard {
  currency: string; is_demo: boolean; onboarded: boolean; today: string; total_balance: Money
  accounts: { id: string; name: string; kind: string; balance: Money; mask: string | null; reported_balance: Money | null }[]
  expected_monthly_income: Money; period: Summary; safe_to_spend: SafeToSpend; recent_transactions: Transaction[]
  categories: CategorySpend[]; income_vs_expense: MonthRow[]; weekly_trend: SeriesPoint[]; daily_trend: SeriesPoint[]
  social: { social: Money; personal: Money; share: number | null; owed_to_me: Money; i_owe: Money }
  upcoming: Upcoming[]; alerts: Alert[]; insights: Insight[]
}

export interface Allocation { id: string; name: string; amount: Money; due_date: string | null; is_done: boolean }
export interface Budget {
  id: string; name: string; period_type: string; amount: Money; category_id: string | null; category: CategoryBrief | null
  start_date: string | null; end_date: string | null; rollover: boolean; is_active: boolean; allocations: Allocation[]
  period_start: string | null; period_end: string | null; spent: Money | null; carried_over: Money | null
  remaining: Money | null; utilization: number | null; status: string | null
}
export interface Goal {
  id: string; name: string; target_amount: Money; target_date: string | null; icon: string; is_archived: boolean
  contributions: { id: string; amount: Money; contributed_on: string; note: string | null }[]
  saved: Money; remaining: Money; progress: number; recommended_weekly: Money | null; recommended_monthly: Money | null; days_left: number | null
}
export interface Recurring {
  id: string; name: string; match_key: string; direction: string; expected_amount: Money; cadence: string
  next_due_date: string | null; last_seen_date: string | null; occurrences: number; status: string; kind: string; category: CategoryBrief | null
}
export interface IngestEvent { id: string; channel: string; message_type: string; status: string; parsed: Record<string, any>; confidence: string; reason: string | null; received_at: string; transaction_id: string | null }
export interface Rule { id: string; match_type: string; pattern: string; category_id: string | null; purpose: string | null; person_id: string | null; origin: string; hit_count: number }
