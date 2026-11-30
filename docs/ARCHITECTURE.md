# Architecture

SENTINEL is a **modular monolith**: one deployable FastAPI service whose code is split into
modules with one-way dependencies and a React SPA. (The Android app in `android/` is standalone and offline; see its README.) One
database, one process type, no message broker. That is the right size for a personal
finance app: easy to run, test and reason about, and each module could be extracted later
because the boundaries are already explicit.

## System context

```mermaid
flowchart LR
    user([Student]) -->|browser| spa[React SPA<br/>Vite · Tailwind · Recharts]
    spa -->|"/api (same origin)"| nginx[nginx<br/>static files + reverse proxy]
    nginx --> api[FastAPI modular monolith]
    api --> pg[(PostgreSQL<br/>source of truth)]
    api -. optional .-> redis[(Redis<br/>dashboard cache · rate limits)]
```

Redis is optional by design: if `REDIS_URL` is empty or Redis is down, the cache is skipped
and rate limiting falls back to an in-process counter. Postgres is the only hard dependency.

## Backend layers

```mermaid
flowchart TB
    subgraph api["app/api  (HTTP: validation, auth, status codes)"]
        A1[auth] --- A2[transactions] --- A3[ingestion] --- A4[people] --- A5[planning] --- A6[insights] --- A7[settings]
    end
    subgraph svc["app/services  (business logic, no HTTP)"]
        S1[transactions] --- S2[ingestion pipeline] --- S3[csv_import] --- S4[analytics] --- S5[planning]
        S6[assistant] --- S7[insights] --- S8[recurring] --- S9[demo] --- S10[auth]
    end
    subgraph pure["Pure engines  (no DB, no I/O: unit-tested exhaustively)"]
        P1[sms_parser] --- P2[categorizer rules] --- P3[budget_engine]
    end
    F[finance.py<br/>the ONE definition of spending, income, cash, person balances]
    api --> svc --> pure
    svc --> F
    F --> M[(models.py · SQLAlchemy 2)]
```

- **`finance.py` is the single source of truth for money semantics.** Every screen, report,
  insight and assistant answer calls the same SQL expressions (`SPEND_EXPR`, `INCOME_EXPR`,
  the person ledger). That is how "no double counting" is guaranteed rather than hoped for.
- **Pure engines** (`sms_parser`, `budget_engine`) take plain values and return plain values,
  so the trickiest logic (parsing 7 bank formats, safe-to-spend edge cases) is tested without
  a database.
- **API modules stay thin**: parse input with Pydantic, call a service, shape the response.

## Ingestion pipeline (SMS / notification / paste)

```mermaid
sequenceDiagram
    autonumber
    participant P as Phone / web paste
    participant API as POST /api/ingest/*
    participant PL as ingestion.Pipeline
    participant SP as sms_parser (pure)
    participant DB as PostgreSQL
    P->>API: text, channel, sender, app_package, received_at
    API->>PL: rate-limited, authenticated
    PL->>PL: channel sms/notification? require user consent (else 403)
    PL->>DB: content hash = SHA-256(user_id + normalised text)
    alt hash already seen
        PL-->>P: duplicate (idempotent resend)
    end
    PL->>SP: classify → bank profile → template → generic regex → validate
    SP-->>PL: type (debit/credit/refund/reversal/failed/otp/promo/balance) + fields + confidence
    alt OTP / promo / balance enquiry
        PL->>DB: event status = ignored (no transaction)
    else failed payment
        PL->>DB: matching pending txn → status failed
    else money movement
        PL->>DB: dedupe: same reference no.? else same amount+direction within window+party
        PL->>DB: pending → success upgrade, or refund/reversal linked to original
        PL->>DB: account by mask (created if new, opening balance back-solved from Avl Bal)
        PL->>DB: categorise (user rules → merchant → person → keywords), confidence
        PL->>DB: confidence < 0.6 → needs_review queue
    end
    PL-->>P: created / updated / duplicate / ignored / needs_review
    Note over PL,DB: Raw message text is never stored, only the hash and parsed fields.
```

## Authentication

```mermaid
sequenceDiagram
    participant B as Browser (SPA)
    participant API
    participant DB
    B->>API: POST /auth/login
    API->>DB: verify bcrypt hash (constant-time path even for unknown emails)
    API-->>B: access JWT (15 min, kept in memory) + refresh token (httpOnly, SameSite=Strict cookie)
    Note over B: page reload → POST /auth/refresh with the cookie restores the session
    B->>API: any request with expired access token
    API-->>B: 401
    B->>API: POST /auth/refresh (deduplicated: concurrent 401s share one refresh)
    API->>DB: token hash valid & unused? mark used, issue new token in the same family
    API-->>B: new access + rotated refresh
    Note over API,DB: Presenting an already-used refresh token = theft signal → whole family revoked
```

- Refresh tokens are random 384-bit values (`secrets.token_urlsafe(48)`) stored **hashed** (SHA-256), never in plain text.
- Non-browser clients get the refresh token in the response body instead of a cookie and must keep
  it in secure storage (for example Android Keystore-backed storage).
- Every query is scoped by `user_id`; `get_owned()` returns **404** (not 403) for another
  user's id so the API does not even confirm the row exists.

## Frontend

- **Data flow**: a small `useApi` hook per screen plus a global `version` counter in
  `DataProvider`. Every successful write calls `bump()`, and every screen's queries depend on
  `version`, so all visible data refreshes after a change without a client-side cache library.
- **Money** arrives as decimal strings and is only converted to numbers at the display edge
  (`lib/format.ts`). Bill-split arithmetic is done in integer paise (`lib/split.ts`).
- **Theming**: JARVIS (cyan) and SPIDER (crimson) are CSS-variable themes on
  `<html data-theme>`; Tailwind colours read those variables. Chart series colours were checked
  for colour-blind separation and contrast on the dark surface.
- **Resilience**: route-level code splitting, an error boundary per screen (a crash in one page
  never blanks the app), `prefers-reduced-motion` respected for animations and charts.

## Deployment shape

```mermaid
flowchart LR
    internet((Internet)) -->|443| tls[TLS terminator<br/>Caddy / cloud LB]
    tls -->|80| fe[frontend container<br/>nginx + built SPA]
    fe -->|/api| be[backend container<br/>uvicorn ×2 workers<br/>alembic upgrade on start]
    be --> db[(postgres:16<br/>volume pgdata)]
    be --> rd[(redis:7)]
```

Only the frontend container publishes a port; the API is reachable solely through nginx,
which is why the API trusts `X-Forwarded-For` for the client IP used by the rate limiter.
