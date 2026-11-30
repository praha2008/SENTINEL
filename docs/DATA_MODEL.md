# Data model

Generated from `backend/app/models.py` by `scripts/gen_er_diagram.py`. The schema itself is created
by the Alembic migration in `backend/alembic/versions/`; CI fails if models and migrations drift.

```mermaid
erDiagram
    accounts ||--o{ transactions : "account_id (opt)"
    budgets ||--o{ budget_allocations : "budget_id"
    categories ||--o{ budgets : "category_id (opt)"
    categories ||--o{ categories : "parent_id (opt)"
    categories ||--o{ merchants : "default_category_id (opt)"
    categories ||--o{ recurring_transactions : "category_id (opt)"
    categories ||--o{ transaction_rules : "category_id (opt)"
    categories ||--o{ transactions : "category_id (opt)"
    merchants ||--o{ transactions : "merchant_id (opt)"
    notification_events ||--o{ ingestion_logs : "event_id (opt)"
    people ||--o{ expense_splits : "person_id"
    people ||--o{ settlements : "person_id"
    people ||--o{ transaction_rules : "person_id (opt)"
    people ||--o{ transactions : "paid_by_person_id (opt)"
    people ||--o{ transactions : "person_id (opt)"
    savings_goals ||--o{ goal_contributions : "goal_id"
    transaction_sources ||--o{ transactions : "source"
    transactions ||--o{ expense_splits : "transaction_id"
    transactions ||--o{ notification_events : "transaction_id (opt)"
    transactions ||--o{ settlements : "transaction_id (opt)"
    transactions ||--o{ transactions : "related_transaction_id (opt)"
    users ||--o{ accounts : "user_id"
    users ||--o{ budgets : "user_id"
    users ||--o{ categories : "user_id"
    users ||--o{ ingestion_logs : "user_id"
    users ||--o{ merchants : "user_id"
    users ||--o{ notification_events : "user_id"
    users ||--o{ password_reset_tokens : "user_id"
    users ||--o{ people : "user_id"
    users ||--o{ recurring_transactions : "user_id"
    users ||--o{ refresh_tokens : "user_id"
    users ||--o{ savings_goals : "user_id"
    users ||--o{ settlements : "user_id"
    users ||--o{ transaction_rules : "user_id"
    users ||--o{ transactions : "user_id"
    users ||--o{ user_settings : "user_id"
    transaction_sources {
        string code PK
        string label
    }
    users {
        uuid id PK
        string email
        string full_name
        string password_hash
        bool is_demo
        bool is_active
        timestamptz created_at
        timestamptz updated_at
    }
    accounts {
        uuid id PK
        uuid user_id FK
        string name
        string kind
        string institution
        string account_mask
        decimal opening_balance
        date opening_date
        bool is_default
        bool is_archived
        decimal last_reported_balance
        timestamptz last_reported_at
        timestamptz created_at
        timestamptz updated_at
    }
    categories {
        uuid id PK
        uuid user_id FK
        string slug
        string name
        uuid parent_id FK
        string icon
        string color
        bool is_system
        bool is_archived
        timestamptz created_at
        timestamptz updated_at
    }
    password_reset_tokens {
        uuid id PK
        uuid user_id FK
        string token_hash
        timestamptz expires_at
        timestamptz used_at
        timestamptz created_at
    }
    people {
        uuid id PK
        uuid user_id FK
        string name
        string relationship_type
        string phone
        string email
        string upi_id
        text notes
        bool is_archived
        timestamptz created_at
        timestamptz updated_at
    }
    refresh_tokens {
        uuid id PK
        uuid user_id FK
        string token_hash
        uuid family_id
        timestamptz expires_at
        timestamptz revoked_at
        uuid replaced_by
        timestamptz created_at
    }
    savings_goals {
        uuid id PK
        uuid user_id FK
        string name
        decimal target_amount
        date target_date
        string icon
        bool is_archived
        timestamptz created_at
        timestamptz updated_at
    }
    user_settings {
        uuid user_id PK
        string currency
        string locale
        string timezone
        decimal expected_monthly_income
        int budget_cycle_start_day
        decimal emergency_reserve
        bool reserve_goal_savings
        decimal small_txn_threshold
        string theme
        bool ingestion_consent
        timestamptz ingestion_consent_at
        bool onboarded
        timestamptz created_at
        timestamptz updated_at
    }
    budgets {
        uuid id PK
        uuid user_id FK
        string name
        string period_type
        decimal amount
        uuid category_id FK
        date start_date
        date end_date
        bool rollover
        bool is_active
        timestamptz created_at
        timestamptz updated_at
    }
    goal_contributions {
        uuid id PK
        uuid goal_id FK
        decimal amount
        date contributed_on
        string note
        timestamptz created_at
    }
    merchants {
        uuid id PK
        uuid user_id FK
        string name
        string normalized_name
        string upi_id
        uuid default_category_id FK
        timestamptz created_at
        timestamptz updated_at
    }
    recurring_transactions {
        uuid id PK
        uuid user_id FK
        string name
        string match_key
        string direction
        decimal expected_amount
        string cadence
        date next_due_date
        date last_seen_date
        int occurrences
        string status
        uuid category_id FK
        string kind
        timestamptz created_at
        timestamptz updated_at
    }
    transaction_rules {
        uuid id PK
        uuid user_id FK
        string match_type
        string pattern
        uuid category_id FK
        string purpose
        uuid person_id FK
        string origin
        int hit_count
        timestamptz created_at
        timestamptz updated_at
    }
    budget_allocations {
        uuid id PK
        uuid budget_id FK
        string name
        decimal amount
        date due_date
        bool is_done
        timestamptz created_at
        timestamptz updated_at
    }
    transactions {
        uuid id PK
        uuid user_id FK
        uuid account_id FK
        decimal amount
        string direction
        string nature
        string status
        timestamptz occurred_at
        string counterparty
        string upi_id
        string payment_method
        uuid category_id FK
        string subcategory
        uuid merchant_id FK
        string description
        string reference_number
        string source FK
        text notes
        text_array tags
        decimal confidence
        string verification_status
        string purpose
        uuid person_id FK
        decimal my_share
        uuid paid_by_person_id FK
        uuid related_transaction_id FK
        decimal reported_balance
        string dedupe_key
        bool is_demo
        timestamptz created_at
        timestamptz updated_at
    }
    expense_splits {
        uuid id PK
        uuid transaction_id FK
        uuid person_id FK
        decimal share_amount
    }
    notification_events {
        uuid id PK
        uuid user_id FK
        string content_hash
        string channel
        string sender
        string app_package
        timestamptz received_at
        string message_type
        string status
        jsonb parsed
        decimal confidence
        uuid transaction_id FK
        string reason
        timestamptz created_at
    }
    settlements {
        uuid id PK
        uuid user_id FK
        uuid person_id FK
        uuid transaction_id FK
        decimal amount
        string direction
        date settled_on
        string note
        timestamptz created_at
    }
    ingestion_logs {
        int id PK
        uuid user_id FK
        uuid event_id FK
        string stage
        string outcome
        string detail
        timestamptz created_at
    }
```

## Integrity rules enforced by the database

| Table | Constraint |
|---|---|
| `users` | unique (email) |
| `accounts` | `kind IN ('bank','cash','wallet','card')` |
| `accounts` | unique (user_id, account_mask) |
| `categories` | unique (user_id, slug) |
| `password_reset_tokens` | unique (token_hash) |
| `people` | unique (user_id, name) |
| `refresh_tokens` | unique (token_hash) |
| `savings_goals` | `target_amount > 0` |
| `user_settings` | `budget_cycle_start_day BETWEEN 1 AND 28` |
| `budgets` | `period_type IN ('monthly','weekly','custom')` |
| `budgets` | `amount >= 0` |
| `goal_contributions` | `amount <> 0` |
| `merchants` | unique (user_id, normalized_name) |
| `recurring_transactions` | `cadence IN ('weekly','monthly','yearly')` |
| `recurring_transactions` | `status IN ('suggested','confirmed','rejected')` |
| `recurring_transactions` | unique (user_id, match_key, direction) |
| `transaction_rules` | `match_type IN ('upi','merchant','keyword')` |
| `transaction_rules` | unique (user_id, match_type, pattern) |
| `transactions` | `purpose IN ('personal','friends','family','shared','gift','loan','other')` |
| `transactions` | `amount > 0` |
| `transactions` | `direction IN ('debit','credit')` |
| `transactions` | `payment_method IN ('upi','card','cash','netbanking','wallet','bank_transfer','other')` |
| `transactions` | `nature IN ('expense','loan_given','repayment','transfer_out','income','refund','reversal','reimbursement','borrowed','transfer_in')` |
| `transactions` | `my_share IS NULL OR (my_share >= 0 AND my_share <= amount)` |
| `transactions` | `status IN ('success','pending','failed')` |
| `transactions` | `(direction = 'debit' AND nature IN ('expense','loan_given','repayment','transfer_out')) OR (direction = 'credit' AND nature IN ('income','refund','reversal','reimbursement','borrowed','transfer_in'))` |
| `transactions` | `confidence >= 0 AND confidence <= 1` |
| `transactions` | `verification_status IN ('verified','auto','needs_review')` |
| `transactions` | unique (user_id, dedupe_key) where dedupe_key IS NOT NULL |
| `transactions` | unique (user_id, reference_number, direction) where reference_number IS NOT NULL |
| `expense_splits` | `share_amount > 0` |
| `expense_splits` | unique (transaction_id, person_id) |
| `notification_events` | unique (user_id, content_hash) |
| `settlements` | `direction IN ('received','paid')` |
