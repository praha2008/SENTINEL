"""Regenerate docs/API.md from the live OpenAPI schema.

    cd backend && python ../scripts/gen_api_docs.py > ../docs/API.md
"""
import sys
from collections import defaultdict

sys.path.insert(0, ".")
from app.main import app  # noqa: E402

spec = app.openapi()
groups: dict[str, list[tuple[str, str, str, bool]]] = defaultdict(list)
for path, ops in spec["paths"].items():
    for method, op in ops.items():
        tag = (op.get("tags") or ["other"])[0]
        summary = (op.get("summary") or "").strip()
        doc = (op.get("description") or "").strip().split("\n")[0]
        auth = path not in {"/api/health", "/api/auth/login", "/api/auth/register", "/api/auth/demo",
                            "/api/auth/refresh", "/api/auth/logout", "/api/auth/forgot-password",
                            "/api/auth/reset-password"}
        groups[tag].append((method.upper(), path, doc or summary, auth))

print("# SENTINEL API reference\n")
print("Generated from the OpenAPI schema by `scripts/gen_api_docs.py`. Interactive docs with request/response")
print("schemas: **`/api/docs`** (Swagger UI) or `/api/redoc` on a running server.\n")
print("Conventions")
print("- Auth: `Authorization: Bearer <access token>` (15 min). Renew with `POST /api/auth/refresh` (httpOnly cookie on web, `refresh_token` in the body on mobile). Refresh tokens rotate; reusing an old one revokes the whole session family.")
print("- Money is always a decimal **string** (`\"180.00\"`), never a float.")
print("- Errors: `{\"error\": {\"code\", \"message\", \"details\"}}` with a matching HTTP status (400/401/403/404/409/422/429).")
print("- Every row is scoped to the signed-in user; another user's id returns 404.\n")
order = ["meta", "auth", "settings", "core", "transactions", "ingestion", "people", "planning", "insights"]
for tag in sorted(groups, key=lambda t: (order.index(t) if t in order else 99, t)):
    print(f"## {tag.capitalize()}\n")
    print("| Method | Path | Auth | Purpose |")
    print("|---|---|---|---|")
    for m, p, d, a in sorted(groups[tag], key=lambda r: (r[1], r[0])):
        print(f"| `{m}` | `{p}` | {'✓' if a else ''} | {d.replace('|', '/')} |")
    print()
print(f"_{sum(len(v) for v in groups.values())} operations._")
