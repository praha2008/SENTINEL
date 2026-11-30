"""SENTINEL API — FastAPI application factory."""
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import auth, core, guide, ingestion, insights, people, planning, settings, transactions
from app.core.config import get_settings
from app.core.db import engine
from app.core.errors import register_error_handlers
from app.core.logging import setup_logging

setup_logging()

# Money must never become a binary float on the wire: encode Decimal as a
# string ("180.00") everywhere, including plain-dict responses.
import decimal  # noqa: E402

from fastapi import encoders  # noqa: E402

encoders.ENCODERS_BY_TYPE[decimal.Decimal] = str


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="SENTINEL API",
        version="1.0.0",
        description="Know where your money goes. Control where it goes next.\n\n"
                    "Authenticate with `POST /api/auth/login`, then send `Authorization: Bearer <access_token>`.",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request.state.request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Server-Timing"] = f"app;dur={(time.perf_counter() - started) * 1000:.1f}"
        return response

    register_error_handlers(app)
    for r in (auth, settings, core, transactions, ingestion, people, planning, insights, guide):
        app.include_router(r.router)

    @app.get("/api/health", tags=["meta"])
    def health():
        db_ok = True
        try:
            with engine.connect() as c:
                c.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        from app.core.cache import get_redis

        return {"status": "ok" if db_ok else "degraded", "database": db_ok, "redis": get_redis() is not None}

    return app


app = create_app()
