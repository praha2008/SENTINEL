# Progress & roadmap

Legend: ✅ done and tested · 🟡 done, partially verified · ⬜ not started

## Delivered

| Area | Status | Evidence |
|---|---|---|
| Backend: 19-table schema, Alembic migration, CHECK constraints | ✅ | `alembic check` clean; schema built from the migration in every test run |
| Auth: register / login / refresh rotation + reuse detection / logout | ✅ | `tests/test_auth.py` |
| Transactions CRUD, search, filters, sort, bulk actions, CSV export | ✅ | `tests/test_transactions.py`, e2e |
| Accounting rules (shares, paid-by, loans, reimbursements, refunds) | ✅ | `tests/test_social.py`, `tests/test_transactions.py`, e2e split-bill step |
| SMS parser (7 banks/apps + generic) and ingestion pipeline | ✅ | `tests/test_sms_parser.py`, `tests/test_ingestion.py`, e2e capture step |
| Categoriser with learned corrections | ✅ | `tests/test_transactions.py`, `tests/test_ingestion.py` |
| Budgets, rollover, planned expenses, safe-to-spend engine | ✅ | `tests/test_budget_engine.py` (23 edge cases), `tests/test_planning.py` |
| Goals, recurring detection, reports, insights, assistant | ✅ | `tests/test_planning.py`, `tests/test_analytics.py` |
| CSV import (mapping, preview, duplicates, summary) | ✅ | `tests/test_csv_import.py` |
| Cross-user isolation | ✅ | `tests/test_isolation.py` |
| Privacy: consent, JSON export, account deletion, no raw SMS stored | ✅ | `tests/test_ingestion.py`, `tests/test_auth.py` |
| Frontend: 14 screens, JARVIS/SPIDER themes, responsive, onboarding, demo mode | ✅ | Vitest (31), screenshot pass desktop + mobile with 0 console errors, e2e |
| Docker Compose (postgres, redis, API, nginx SPA) | ✅ | built and run; all services healthy; e2e passes against it |
| CI workflow (backend, frontend, Docker e2e, Android) | 🟡 | written and validated locally piece by piece; not yet run on GitHub |
| Android core: SMS parser (incl. Indian Bank), capture & dedupe, ledger, budget, guide, UPI, backup | ✅ | 43 JUnit tests |
| Android app (standalone, offline): capture + Yes/No notifications, Room, reminders, Scan & Pay, Compose UI, backup/reset | ✅ | compiles; 11 Robolectric tests (database, notification flow, every screen); signed release APK. Not yet run on a physical phone |
| Installable web app (PWA): icon, home-screen install, offline screen | ✅ | manifest + service worker checked in Chromium: no installability errors; offline screen and auto-reopen tested with Playwright |
| Forgot password by email, change password | ✅ | `tests/test_password_reset.py` (7), browser run of the full reset flow |
| Docs: README, architecture, ER diagram, API reference | ✅ | `docs/` (ER and API docs are generated from code) |

## Next steps (in priority order)

1. ⬜ Install the APK on a real phone and confirm a real bank SMS produces the Yes / No question
   (OnePlus: also check it survives battery optimisation).
2. ⬜ Collect anonymised SMS formats from more banks (Canara, Bank of Baroda, PNB, Union) and add templates.
3. ⬜ Push to GitHub and get the CI workflow green.
4. ⬜ Deploy (VM + Caddy, or Render/Railway) and add the live URL to the README.
5. 🟡 Password reset done; email verification still to do.
6. ⬜ More bank SMS templates (Paytm Payments Bank, Bank of Baroda, PNB, Yes Bank), driven by
   anonymised samples that land in the review queue.
7. ✅ Spending nudges and friend reminders as notifications in the Android app.
8. ⬜ Optional 2FA (TOTP).
9. ⬜ Account Aggregator (India's consent-based open-banking framework) as a future data source.

## Known rough edges

- Recurring detection suggests patterns after 2 monthly occurrences, so a friend group's
  monthly pizza night can show up as a "subscription" suggestion (you can reject it).
- The demo dataset is generated relative to today's date; on the first day of a month the
  current-period charts are naturally sparse.
