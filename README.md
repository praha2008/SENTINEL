# SENTINEL

**A personal expense tracker for students that lives on your phone.** When your bank's SMS
arrives it asks *"You spent ₹300 at Geetham, right?"*, keeps your own monthly limit, tracks
who owes whom, and lets you scan a UPI QR to see *"you'll still have ₹2,600"* before paying in
GPay or Navi.

![SENTINEL on Android](docs/screenshots/android/showcase.png)

- **Android app** ([`android/`](android/README.md)): offline, no account, no internet permission.
  Kotlin, Jetpack Compose, Room, WorkManager, CameraX + ZXing. 64 automated tests, including
  an SMS-notification → Yes/No flow and a test that renders every screen.
  Install steps: [docs/INSTALL_ANDROID.md](docs/INSTALL_ANDROID.md).
- **Web edition** (below): the same money logic as a full-stack app, with a FastAPI + PostgreSQL
  backend and a React + TypeScript dashboard, for people who want a big-screen view.

Every figure comes from a deterministic calculation over your own records; no AI model invents
numbers. Money is stored as exact integers (paise), never floating point.

---

# SENTINEL Web: the full-stack edition

**An intelligent personal-finance command center for students.** It tracks where your money
goes, separates what you spend on yourself from what you spend on friends and family, tells
you how much is *safe to spend today*, and turns bank SMS and payment notifications into
transactions automatically.

![Command Center](docs/screenshots/dashboard.png)

> FastAPI + PostgreSQL backend, React + TypeScript frontend, Docker Compose deployment, CI,
> automated tests and a browser-driven end-to-end journey.


## Contents

- [Features](#features)
- [Quick start (Docker)](#quick-start-docker)
- [Local development](#local-development)
- [Testing](#testing)
- [How the money is counted](#how-the-money-is-counted)
- [Safe-to-spend](#safe-to-spend)
- [Auto-capture](#auto-capture-sms--notifications)
- [Security & privacy](#security--privacy)
- [Architecture](#architecture)
- [Screenshots](#screenshots)
- [Deployment](#deployment)
- [Limitations](#limitations)
- [Interview notes: key decisions](#interview-notes-key-decisions)
- [Project layout](#project-layout)

## Features

| | Module | What it does |
|---|---|---|
| A | **Command Center** | Safe-to-spend today, budget ring, balances, income vs spending, daily trend, top categories, personal vs social split, upcoming payments, insights, recent activity |
| B | **Transactions** | Create / edit / delete, full-text search, filters (date range, category, purpose, person, direction, payment method, review status), sorting, pagination, bulk categorise / tag / verify / delete, CSV export |
| C | **Auto-capture** | Paste or forward bank SMS / UPI notifications; deterministic parser for HDFC, SBI, ICICI, Axis, Kotak, Google Pay, PhonePe + generic fallback; OTP / promo / balance / failed detection; refunds and reversals linked to originals; duplicate detection; review queue |
| D | **Categorisation** | Rule cascade (your UPI rules → merchant rules → known people → keywords → built-in merchant map) with confidence scores; every correction you make becomes a rule |
| E | **Social spending** | Purpose on every transaction (personal, friends, family, shared, gift, loan); people profiles with a running ledger; % of spending on others; monthly comparison |
| F | **Budgets & safe-to-spend** | Monthly / weekly / custom budgets, category budgets, rollover, planned expenses, emergency reserve, real remaining days, pace & projections |
| G | **Insights** | ~11 rule-based insights (weekend spending, largest category, money owed, pace, small-payment leaks…), each computed from your data, with "not enough data yet" when that is the honest answer |
| H | **Splits & settlements** | Split a bill (only your share is spending), "someone else paid for me", loans, settle-ups, who-owes-whom |
| I | **Goals** | Savings goals with contributions/withdrawals, required weekly/monthly pace; optionally earmarked out of safe-to-spend |
| J | **Recurring** | Detects subscriptions, bills and regular income from history; confirm / reject; feeds upcoming payments and safe-to-spend |
| K | **Reports** | Any date range: summary, trend, categories, merchants, people, weekday pattern, budget history; CSV report download |
| L | **Assistant** | Natural-language questions ("Can I afford ₹500 today?", "How much did I spend on Rahul?") answered by deterministic queries, with the data sources shown |
| M | **CSV import** | Upload a bank statement, auto-detected column mapping you can adjust, preview with per-row errors, duplicate skipping, import summary |
| N | **Security** | bcrypt, short-lived JWT + rotating refresh tokens with reuse detection, strict per-user isolation, rate limiting, no raw SMS stored, explicit capture consent, data export (JSON) and account deletion |

Plus: JARVIS (cyan) and SPIDER (crimson) HUD themes, fully responsive layout with a mobile
bottom bar, onboarding and demo mode. The standalone [Android app](android/README.md) shares the same money rules.

**Nothing is hard-coded.** The ₹3,000 you will see in the demo is just the demo account's
example allowance. Your income, budget, cycle start day, emergency reserve, currency and
timezone are all settings.

## Quick start (Docker)

Requirements: Docker with Compose v2.

```bash
cp .env.example .env
# put a random value in JWT_SECRET:
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up --build
```

Open **http://localhost:8080**.

- **Try it instantly:** click **Explore the live demo**. You get your own isolated demo account
  with three months of realistic student data (auto-deleted after 24 h), clearly labelled
  *DEMO DATA*.
- **Fixed demo login** (handy for showing someone):
  ```bash
  docker compose exec backend python -m scripts.seed_demo
  # → demo@sentinel.app / SentinelDemo2026  (override with SENTINEL_DEMO_EMAIL / SENTINEL_DEMO_PASSWORD)
  ```
- **Your own data:** click *Create an account*. Onboarding asks for your monthly income,
  current balance and reserve; nothing else is assumed.

Interactive API docs: http://localhost:8080/api/docs

## Local development

Requirements: Python 3.12+, Node 20+, PostgreSQL 14+ (Redis optional).

```bash
# Database
createuser -s sentinel; psql -c "ALTER USER sentinel PASSWORD 'sentinel'"
createdb -O sentinel sentinel; createdb -O sentinel sentinel_test

# Backend (http://localhost:8000, docs at /api/docs)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env        # set ENVIRONMENT=development and DATABASE_URL for localhost
alembic upgrade head
uvicorn app.main:app --reload

# Frontend (http://localhost:5173, proxies /api to :8000)
cd frontend
npm ci
npm run dev
```

## Testing

All of these were run and pass on the current code:

| Suite | Count | Command | Covers |
|---|---|---|---|
| Backend (pytest, real PostgreSQL) | **119** | `cd backend && pytest` | SMS parser per bank, budget engine edge cases, auth & token rotation, password reset, transactions & accounting rules, ingestion pipeline, social/ledger maths, planning, analytics, CSV import, cross-user isolation |
| Frontend unit/component (Vitest + Testing Library) | **31** | `cd frontend && npm test` | INR formatting, split arithmetic in paise, API client refresh de-duplication, date ranges, UI components, error boundary, Assistant page |
| End-to-end (Playwright, real browser + real API) | **10 steps** | `node scripts/e2e.cjs` | Register → onboard → add person → split a ₹600 bill → verify only ₹300 counts → settle up → SMS capture with consent → auto-categorised → assistant answer → sign out/in |
| Android core (JUnit, Kotlin/JVM) | **25** | `cd android && ./gradlew :core:test` | Capture policy, fingerprints, API client token rotation, sync engine batching/backoff; one test drives the **real backend** when `SENTINEL_API_URL` is set |

Also verified: `alembic check` (models match migrations), `tsc` strict typecheck, production
build, a screenshot pass of every screen on desktop and mobile with zero console errors
(`node scripts/screenshots.cjs`), and the full Docker Compose stack (all services healthy,
the e2e journey passes against it).

Backend tests use the real Alembic migrations to build the schema, so migrations are tested
too. They need a `sentinel_test` database (see Local development).

CI (`.github/workflows/ci.yml`) runs the backend, frontend, Docker e2e and Android jobs on
every push and pull request.

## How the money is counted

Every transaction has a **direction** (debit/credit) and a **nature**. The database enforces
which natures are valid for which direction, and `backend/app/services/finance.py` defines
spending and income once for the whole app.

| Situation | Recorded as | Counts as my spending? | Counts as income? | Effect on people |
|---|---|---|---|---|
| Lunch for myself | expense, purpose *personal* | ✅ full amount | | |
| Treat / gift for a friend | expense, purpose *friends / gift* | ✅ (social spending) | | none: nothing expected back |
| I pay ₹600 for 3 people | expense with `my_share` 200 + splits 200/200 | ✅ **only ₹200** | | each friend owes ₹200 |
| Friend pays for my movie ticket | expense, *paid by* friend | ✅ | | I owe them; my bank balance unchanged |
| I lend ₹500 | loan_given | ❌ | | they owe ₹500 |
| They pay me back / reimburse | reimbursement | ❌ | ❌ **not income** | reduces what they owe |
| I borrow ₹200 | borrowed | ❌ | ❌ | I owe them |
| Refund / reversal | refund / reversal, linked to the original | reduces spending (net) | ❌ | |
| Allowance from family | income | | ✅ | |
| Failed / pending payment | status failed / pending | ❌ until successful | | |
| Moving money between my accounts | transfer_out / transfer_in | ❌ | ❌ | |

Because every number in the app uses the same definitions, a shared bill can never be
counted twice and a reimbursement can never inflate your income.

## Safe-to-spend

```
available      = current funds − upcoming bills & planned expenses − emergency reserve − goal savings (optional)
daily (cash)   = max(available, 0) ÷ remaining days in the budget period (today included)
daily (budget) = max(budget + rollover − spent so far, 0) ÷ remaining days
safe today     = min(daily cash, daily budget)       never negative
```

The period uses real calendar month lengths and your chosen cycle start day (e.g. the 25th if
your allowance arrives then). The engine is a pure function with dedicated tests for the
edges: last day of the period, February in leap and non-leap years, custom cycle days across
month and year boundaries, overspent budgets, negative balances, commitments larger than funds,
and a zero budget. It also
reports burn rate, projected period spend, projected end balance and a pace status (on track /
ahead of pace / over budget).

## Auto-capture (SMS & notifications)

1. **Web:** paste any bank SMS on the *Auto-Capture* screen; preview the parse before saving.
2. **API:** `POST /api/ingest` and `/api/ingest/batch` accept messages from any client.
   (The [Android app](android/README.md) is standalone: it parses messages on the phone with a
   Kotlin port of the same parser and never talks to a server.)

Server-side, every message goes through consent check → idempotency hash → deterministic
parser → duplicate detection (reference number, then amount/direction/time/party) → pending
→ success upgrades, failed-payment handling, refund/reversal linking → categorisation →
review queue when confidence is low. **The raw text is never stored.**

What SENTINEL does *not* claim: Google Pay and PhonePe have **no public API** for transaction
history, and the app does not use SMS-reading permissions or accessibility services.

## Security & privacy

- Passwords: bcrypt (cost 12); login takes the same time whether or not the email exists.
- Forgot password: a one-time emailed link (30 minutes, only the newest link works, stored
  hashed). The reply never reveals whether an email is registered. Resetting or changing the
  password signs out every device. Email goes through any SMTP provider (`SMTP_*` in `.env`);
  without one, development mode prints the link in the backend log.
- Sessions: 15-minute access JWT held in memory (not localStorage); opaque refresh token in an
  httpOnly, SameSite=Strict cookie, stored hashed server-side, **rotated on every use**, and
  reuse of an old one revokes the whole session family.
- Isolation: every query is scoped to the signed-in user; foreign ids return 404. Dedicated
  isolation tests try to read, modify, delete and reference another user's records.
- Rate limits on auth and ingestion (Redis-backed, in-memory fallback).
- Security headers (CSP, frame denial, nosniff, referrer policy) from both nginx and the API.
- CSV export guards against spreadsheet formula injection.
- Raw SMS text is never stored or logged; only a SHA-256 fingerprint and the parsed fields.
- Automatic capture requires explicit consent (off by default), revocable in Settings.
- Data & privacy: download all your data as JSON; delete your account and everything in it.
- Production refuses to start with a weak or default `JWT_SECRET`.
- Demo data lives only in accounts flagged `is_demo`, is labelled in the UI, and expires.

## Architecture

Modular monolith: FastAPI service with thin API modules over business services, pure
calculation engines, and one shared definition of money semantics; React SPA; optional Redis;
PostgreSQL as the source of truth.

```mermaid
flowchart LR
    spa[React SPA] -->|/api| nginx --> api[FastAPI]
    api --> pg[(PostgreSQL)]
    api -.-> redis[(Redis, optional)]
```

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): module layering, ingestion and auth sequence
  diagrams, frontend data flow, deployment shape
- [docs/DATA_MODEL.md](docs/DATA_MODEL.md): full ER diagram (19 tables) and every database constraint
- [docs/API.md](docs/API.md): all 71 endpoints; live Swagger UI at `/api/docs`
- [docs/TODO.md](docs/TODO.md): progress list and roadmap

## Screenshots

| | |
|---|---|
| ![Transactions](docs/screenshots/transactions.png) | ![Social spending](docs/screenshots/social.png) |
| Transactions: search, filters, bulk actions | Social spending: personal vs on others |
| ![Budgets](docs/screenshots/budgets.png) | ![Reports](docs/screenshots/reports.png) |
| Budgets with the safe-to-spend breakdown | Reports over any range |
| ![Auto-capture](docs/screenshots/ingest-preview.png) | ![Assistant](docs/screenshots/assistant-answers.png) |
| Parsing a bank SMS | Assistant answering from your data |
| ![People](docs/screenshots/people.png) | ![SPIDER theme](docs/screenshots/dashboard-spider.png) |
| People & who owes whom | SPIDER theme |

Mobile: ![](docs/screenshots/m-dashboard.png) ![](docs/screenshots/m-transactions.png) ![](docs/screenshots/m-social.png)

All screenshots are regenerated by `node scripts/screenshots.cjs docs/screenshots` (add `--mobile` for phone size).

## Deployment

The Compose stack is production-shaped: migrations run on start, the API is only reachable
through nginx, health checks gate startup, and secrets come from `.env`.

**Any Linux VM (recommended for a portfolio):**

1. Install Docker, clone the repo, `cp .env.example .env`, set `JWT_SECRET`,
   `POSTGRES_PASSWORD`, `ENVIRONMENT=production`.
2. Put TLS in front, e.g. Caddy: `your.domain { reverse_proxy localhost:8080 }`.
3. Set `COOKIE_SECURE=true` once served over HTTPS.
4. `docker compose up -d --build`. Back up the `pgdata` volume (`pg_dump`) on a schedule.

**Managed platforms (Render / Railway / Fly.io):** deploy `backend/Dockerfile` as a web
service with a managed PostgreSQL (`DATABASE_URL`, `postgresql+psycopg://…`) and optional Redis,
and `frontend/Dockerfile` as a second service. If the two end up on different domains, set
`CORS_ORIGINS` to the frontend's origin and note that the SameSite=Strict refresh cookie
requires them to be same-site; serving both under one domain (as the bundled nginx does) is
simplest.

**Current status:** not deployed to a public URL yet. The stack has been built and run with
Docker Compose locally (all services healthy, e2e passing against it).

## Limitations

- **Android app tested on simulated Android, not yet on a physical phone.** It compiles, and
  its database, notification flow and every screen are covered by Robolectric tests, but real
  bank SMS on real phones are the final check. See [android/README.md](android/README.md).
- **Parser coverage is rule-based.** It handles the common formats of 7 banks/apps plus a
  generic fallback; unusual formats land in the review queue rather than being guessed.
- **Single currency per user**; no FX conversion.
- **Assistant** understands a fixed set of question types (affordability, balances, owed,
  spending by person/category/period, comparisons). It says so when it doesn't understand.
- **No bank account linking** (no Account Aggregator / open-banking integration).
- No email verification yet; no 2FA.
- Recurring detection needs at least 2 occurrences (3 for weekly patterns) before it suggests anything.

## Interview notes: key decisions

1. **Modular monolith over microservices.** One deployable, one database, transactions across
   modules for free. Boundaries are enforced by module layering, so extraction later is possible.
2. **One definition of "spending".** `finance.py` holds the SQL expressions every feature uses;
   this is what makes "no double counting" a property of the design, not of each feature.
3. **Direction + nature with a CHECK constraint.** Invalid combinations (a "credit expense")
   cannot be stored, whatever the API or a future bug does.
4. **Decimal everywhere, strings on the wire.** `NUMERIC(14,2)` in Postgres, `Decimal` in Python,
   decimal strings in JSON, paise integers for client-side split maths. Floats never touch money.
5. **Deterministic parsing and assistant.** Financial numbers must be explainable and
   reproducible; regex templates per bank plus a validated generic fallback, with confidence
   scores that route uncertain cases to human review.
6. **Idempotent ingestion.** A per-user SHA-256 content hash with a unique index makes retries
   safe; mobile clients can resend after a lost response without creating duplicates.
7. **Refresh-token rotation with reuse detection.** Limits the damage of a stolen token; the
   access token lives in memory to limit XSS exposure, the refresh token in an httpOnly cookie.
8. **404 instead of 403 for other users' data.** Doesn't leak which ids exist.
9. **Pure engines for the hard parts.** The parser and safe-to-spend calculator are plain
   functions, so edge cases are cheap to test exhaustively.
10. **Redis is an optimisation, not a dependency.** Versioned cache keys (`bump_user_version`)
    make invalidation a single increment; everything works without Redis.
11. **Tests against real Postgres, schema from real migrations.** Partial unique indexes and
    date functions behave differently in SQLite; testing the migrations catches drift.
12. **Consent and data minimisation by design.** Capture is opt-in on both phone and server; the
    phone drops non-financial messages; the server never stores the raw text.

## Project layout

```
backend/            FastAPI app
  app/api/          HTTP routers (thin)
  app/services/     business logic: ingestion, sms_parser, categorizer, budget_engine,
                    finance (money semantics), analytics, insights, assistant, csv_import, …
  app/models.py     SQLAlchemy models · app/schemas.py Pydantic models
  alembic/          migrations
  scripts/          seed_demo.py
  tests/            pytest suite (real Postgres)
frontend/           React + TypeScript + Vite SPA (src/pages, src/components, src/lib)
android/            standalone Android app (:core pure-Kotlin logic, :app Compose UI + capture)
docs/               architecture, data model, API reference, TODO, screenshots
scripts/            e2e.cjs, screenshots.cjs, API/ER doc generators
docker-compose.yml  full stack · .env.example · .github/workflows/ci.yml
```

## License

MIT. See [LICENSE](LICENSE).
