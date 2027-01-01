"""
main.py — CIS Audit SaaS API
"""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from mangum import Mangum
from sqlalchemy import text
from sqlalchemy.orm import Session

# Configure logging before the modules below log anything at import time.
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

from config_env import APP_ENV, FRONTEND_URL
from database import Base, engine, get_db, is_ephemeral, test_connection
from middleware import setup_error_handlers
from middleware.csrf_protection import CSRFMiddleware
from middleware.error_handler import RequestContextMiddleware
from middleware.rate_limiter import RateLimiterMiddleware
from middleware.security_headers import SecurityHeadersMiddleware
from routes import analytics, auth, billing, compliance, downloads, exports, orgs, reports, scans

logger = logging.getLogger(__name__)

VERSION = "3.1.0"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create missing tables. An unreachable database is logged, not fatal."""
    success, message = test_connection()
    if success:
        Base.metadata.create_all(bind=engine)
        logger.info("Database ready")
    else:
        logger.error("%s. Requests will return 503 until it is reachable.", message)
    yield


app = FastAPI(
    title       = "CIS Audit Dashboard — Enterprise SaaS API",
    description = "CIS Benchmark security auditing with multi-tenant organizations",
    version     = VERSION,
    docs_url    = "/api/docs",
    redoc_url   = "/api/redoc",
    openapi_url = "/api/openapi.json",
    lifespan    = lifespan,
)

setup_error_handlers(app)

# ── Middleware ───────────────────────────────────────────
# The last one added runs first. CORS must be outermost so that every response,
# including a 429, 403 or 500, carries the headers a browser needs to read it.
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CSRFMiddleware,
    exempt_paths={
        "/auth/login", "/auth/logout", "/auth/logout-all", "/auth/register", "/auth/refresh",
        "/auth/password-reset/request", "/auth/password-reset/confirm",
        "/auth/verify-email", "/auth/verify-email/request",
    },
)
app.add_middleware(RateLimiterMiddleware, requests_limit=5000, window_seconds=3600)
app.add_middleware(SecurityHeadersMiddleware)
if APP_ENV == "development":
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "backend"])

origins = {origin.strip().rstrip("/") for origin in os.getenv("ALLOWED_ORIGINS", "").split(",") if origin.strip()}
origins.discard("*")  # a wildcard with credentials would let any website call the API as the user
origins.add(FRONTEND_URL)
if APP_ENV == "development":
    origins.update({"http://localhost:3000", "http://localhost:5173", "http://127.0.0.1:5173"})

app.add_middleware(
    CORSMiddleware,
    allow_origins     = sorted(origins),
    allow_credentials = True,
    allow_methods     = ["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers     = ["*"],
    expose_headers    = ["Content-Disposition", "Retry-After", "X-Request-ID"],
    max_age           = 3600,
)

# ── API Routers ──────────────────────────────────────────
app.include_router(auth.router,       prefix="/auth",     tags=["Auth"])
app.include_router(scans.router,      prefix="/api",      tags=["Scans"])
app.include_router(analytics.router,  prefix="/api",      tags=["Analytics"])
app.include_router(reports.router,    prefix="/api",      tags=["Reports"])
app.include_router(billing.router,    prefix="/billing",  tags=["Billing"])
app.include_router(orgs.router,       prefix="/orgs",     tags=["Organizations"])
app.include_router(compliance.router, prefix="/api",      tags=["Compliance"])
app.include_router(downloads.router,  prefix="",          tags=["Downloads"])
app.include_router(exports.router,    prefix="/api",      tags=["Exports"])


# ── Health Check ─────────────────────────────────────────
@app.get("/", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "message": f"CIS Audit SaaS API v{VERSION}",
        "version": VERSION,
        "environment": APP_ENV,
    }


@app.get("/health", tags=["Health"])
def liveness_probe():
    """Is the process up? Does not touch the database."""
    return {"status": "alive"}


@app.get("/health/ready", tags=["Health"])
def readiness_probe(db: Session = Depends(get_db)):
    """Can the app serve requests? Checks the database."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check failed")
        return JSONResponse(status_code=503, content={"status": "not_ready", "database": "disconnected"})
    return {
        "status": "ready",
        "database": "connected",
        "storage": "ephemeral" if is_ephemeral else "persistent",
    }


# ── Serverless handler ───────────────────────────────────
handler = Mangum(app, lifespan="off")
