# SENTINEL API reference

Generated from the OpenAPI schema by `scripts/gen_api_docs.py`. Interactive docs with request/response
schemas: **`/api/docs`** (Swagger UI) or `/api/redoc` on a running server.

Conventions
- Auth: `Authorization: Bearer <access token>` (15 min). Renew with `POST /api/auth/refresh` (httpOnly cookie on web, `refresh_token` in the body on mobile). Refresh tokens rotate; reusing an old one revokes the whole session family.
- Money is always a decimal **string** (`"180.00"`), never a float.
- Errors: `{"error": {"code", "message", "details"}}` with a matching HTTP status (400/401/403/404/409/422/429).
- Every row is scoped to the signed-in user; another user's id returns 404.

## Meta

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/health` |  | Health |

## Auth

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `POST` | `/api/auth/change-password` | ✓ | Change the password while signed in. Signs out every device, this one included. |
| `POST` | `/api/auth/demo` |  | Create a fresh, isolated demo account pre-filled with fictional data. |
| `POST` | `/api/auth/forgot-password` |  | Email a one-time password reset link (same reply whether or not the email exists). |
| `POST` | `/api/auth/login` |  | Login |
| `POST` | `/api/auth/logout` |  | Logout |
| `GET` | `/api/auth/me` | ✓ | Me |
| `POST` | `/api/auth/refresh` |  | Refresh |
| `POST` | `/api/auth/register` |  | Register |
| `POST` | `/api/auth/reset-password` |  | Set a new password using the emailed token. Works once; signs out every device. |

## Settings

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `POST` | `/api/onboarding` | ✓ | First-run setup: income, budget and current balance. Nothing is hardcoded. |
| `POST` | `/api/privacy/delete-account` | ✓ | Permanently delete the account and all financial data (cascades). |
| `GET` | `/api/privacy/export` | ✓ | Full JSON export of everything we store about the user (data portability). |
| `GET` | `/api/settings` | ✓ | Get Settings |
| `PATCH` | `/api/settings` | ✓ | Update Settings |

## Transactions

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/transactions` | ✓ | List Transactions |
| `POST` | `/api/transactions` | ✓ | Create |
| `POST` | `/api/transactions/bulk` | ✓ | Bulk |
| `GET` | `/api/transactions/export.csv` | ✓ | Export |
| `POST` | `/api/transactions/import/commit` | ✓ | Import Commit |
| `POST` | `/api/transactions/import/preview` | ✓ | Import Preview |
| `DELETE` | `/api/transactions/{txn_id}` | ✓ | Delete |
| `GET` | `/api/transactions/{txn_id}` | ✓ | Get One |
| `PATCH` | `/api/transactions/{txn_id}` | ✓ | Update |

## Ingestion

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `POST` | `/api/ingest/batch` | ✓ | Used by the Android app to flush its offline queue. Idempotent per message. |
| `GET` | `/api/ingest/events` | ✓ | List Events |
| `POST` | `/api/ingest/events/{event_id}/confirm` | ✓ | Confirm |
| `POST` | `/api/ingest/events/{event_id}/reject` | ✓ | Reject |
| `GET` | `/api/ingest/logs` | ✓ | Logs |
| `POST` | `/api/ingest/message` | ✓ | Ingest One |
| `POST` | `/api/ingest/parse` | ✓ | Dry run: show what the parser extracts without saving anything. |
| `GET` | `/api/ingest/stats` | ✓ | Stats |

## Planning

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `DELETE` | `/api/allocations/{allocation_id}` | ✓ | Delete Allocation |
| `PATCH` | `/api/allocations/{allocation_id}` | ✓ | Toggle Allocation |
| `GET` | `/api/budgets` | ✓ | List Budgets |
| `POST` | `/api/budgets` | ✓ | Create Budget |
| `DELETE` | `/api/budgets/{budget_id}` | ✓ | Delete Budget |
| `PATCH` | `/api/budgets/{budget_id}` | ✓ | Update Budget |
| `POST` | `/api/budgets/{budget_id}/allocations` | ✓ | Add Allocation |
| `GET` | `/api/goals` | ✓ | List Goals |
| `POST` | `/api/goals` | ✓ | Create Goal |
| `DELETE` | `/api/goals/{goal_id}` | ✓ | Delete Goal |
| `PATCH` | `/api/goals/{goal_id}` | ✓ | Update Goal |
| `POST` | `/api/goals/{goal_id}/contributions` | ✓ | Contribute |
| `GET` | `/api/recurring` | ✓ | List Recurring |
| `POST` | `/api/recurring` | ✓ | Create Recurring |
| `POST` | `/api/recurring/detect` | ✓ | Detect |
| `DELETE` | `/api/recurring/{rec_id}` | ✓ | Delete Recurring |
| `PATCH` | `/api/recurring/{rec_id}` | ✓ | Update Recurring |
| `GET` | `/api/safe-to-spend` | ✓ | Safe To Spend |

## Accounts & categories

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/accounts` | ✓ | List Accounts |
| `POST` | `/api/accounts` | ✓ | Create Account |
| `DELETE` | `/api/accounts/{account_id}` | ✓ | Delete Account |
| `PATCH` | `/api/accounts/{account_id}` | ✓ | Update Account |
| `GET` | `/api/categories` | ✓ | List Categories |
| `POST` | `/api/categories` | ✓ | Create Category |
| `DELETE` | `/api/categories/{category_id}` | ✓ | Delete Category |
| `PATCH` | `/api/categories/{category_id}` | ✓ | Update Category |
| `GET` | `/api/rules` | ✓ | List Rules |
| `POST` | `/api/rules` | ✓ | Create Rule |
| `DELETE` | `/api/rules/{rule_id}` | ✓ | Delete Rule |

## Analytics & insights

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/analytics/report` | ✓ | Everything the Reports screen needs for a date range, in one round trip. |
| `GET` | `/api/analytics/social` | ✓ | Social |
| `GET` | `/api/analytics/summary` | ✓ | Summary |
| `POST` | `/api/assistant/ask` | ✓ | Ask |
| `GET` | `/api/dashboard` | ✓ | Dashboard |
| `GET` | `/api/insights` | ✓ | Get Insights |
| `GET` | `/api/reports/export.csv` | ✓ | Report Csv |

## People & settlements

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/people` | ✓ | List People |
| `POST` | `/api/people` | ✓ | Create Person |
| `DELETE` | `/api/people/{person_id}` | ✓ | Delete Person |
| `GET` | `/api/people/{person_id}` | ✓ | Person Detail |
| `PATCH` | `/api/people/{person_id}` | ✓ | Update Person |
| `POST` | `/api/people/{person_id}/settle` | ✓ | Record a settle-up. 'received' = they paid me back (reimbursement, not income); |

_74 operations._
