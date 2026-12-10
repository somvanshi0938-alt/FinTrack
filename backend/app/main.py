"""FastAPI application entrypoint, security middleware, observability, and API routing."""

from contextlib import asynccontextmanager
import logging
import time
import uuid

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import accounts, admin, analytics, auth, imports, notifications, planning, reports, transactions
from app.core.cache import cache
from app.core.config import get_settings
from app.core.logging_config import configure_logging, correlation_id_ctx
from app.core.metrics import (
    ACTIVE_DB_CONNECTIONS,
    HTTP_REQUEST_DURATION,
    HTTP_REQUESTS_TOTAL,
    metrics_payload,
)
from app.database.session import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.services.audit_service import ensure_system_categories
from app.services.categorizer_service import categorizer_service

configure_logging()
logger = logging.getLogger("fintrackk.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_system_categories(db)
        categorizer_service.sync_model_version(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="FinTrackK API",
        version="1.0.0",
        description="Intelligent Personal Finance & Expense Management System API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def observability_and_security_middleware(request: Request, call_next):
        corr_id = request.headers.get("X-Correlation-ID") or uuid.uuid4().hex
        token = correlation_id_ctx.set(corr_id)
        start = time.perf_counter()

        # Basic rate limit per client IP on API paths
        client_ip = request.client.host if request.client else "unknown"
        if request.url.path.startswith("/api/") and settings.APP_ENV != "test":
            allowed = cache.check_rate_limit(f"{client_ip}:{request.url.path[:24]}", settings.RATE_LIMIT_PER_MINUTE)
            if not allowed:
                correlation_id_ctx.reset(token)
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "Rate limit exceeded. Please retry shortly."},
                )

        try:
            response = await call_next(request)
        except Exception:
            duration = time.perf_counter() - start
            HTTP_REQUESTS_TOTAL.labels(request.method, request.url.path, "500").inc()
            HTTP_REQUEST_DURATION.labels(request.method, request.url.path).observe(duration)
            logger.exception("Unhandled exception for %s %s", request.method, request.url.path)
            correlation_id_ctx.reset(token)
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"detail": "Internal server error", "correlation_id": corr_id},
            )

        duration = time.perf_counter() - start
        HTTP_REQUESTS_TOTAL.labels(request.method, request.url.path, str(response.status_code)).inc()
        HTTP_REQUEST_DURATION.labels(request.method, request.url.path).observe(duration)

        response.headers["X-Correlation-ID"] = corr_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/v1/auth") else "private, max-age=0"

        correlation_id_ctx.reset(token)
        return response

    @app.get("/health", tags=["Infrastructure"])
    def health():
        return {"status": "ok", "service": "FinTrackK"}

    @app.get("/ready", tags=["Infrastructure"])
    def ready():
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            ACTIVE_DB_CONNECTIONS.set(1)
            cache_backend = cache.ping()
            return {"status": "ready", "database": "connected", "cache": cache_backend}
        except Exception:
            ACTIVE_DB_CONNECTIONS.set(0)
            return JSONResponse(status_code=503, content={"status": "not_ready", "database": "disconnected"})
        finally:
            db.close()

    @app.get("/metrics", tags=["Infrastructure"])
    def metrics():
        payload, media_type = metrics_payload()
        return Response(content=payload, media_type=media_type)

    api_prefix = "/api/v1"
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(accounts.router, prefix=api_prefix)
    app.include_router(transactions.router, prefix=api_prefix)
    app.include_router(planning.router, prefix=api_prefix)
    app.include_router(analytics.router, prefix=api_prefix)
    app.include_router(imports.router, prefix=api_prefix)
    app.include_router(reports.router, prefix=api_prefix)
    app.include_router(notifications.router, prefix=api_prefix)
    app.include_router(admin.router, prefix=api_prefix)

    return app


app = create_app()
