"""
Database configuration: SQLite for development, PostgreSQL for production.

If the database is unreachable the app still starts, requests get a clear 503, and
it recovers by itself once the database is back. It never swaps in a different
database, because that looks healthy while losing every write.
"""
import logging
import os
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool

from config_env import IS_PRODUCTION

logger = logging.getLogger(__name__)


def normalize_database_url(url: str) -> str:
    """Accept the postgres:// URLs that hosts hand out and select the psycopg 3 driver."""
    url = url.strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _resolve_database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        return normalize_database_url(url)
    if IS_PRODUCTION:
        raise RuntimeError(
            "DATABASE_URL is not set. Point it at a persistent PostgreSQL database. "
            "For local work set APP_ENV=development to use SQLite."
        )
    logger.warning("DATABASE_URL not set, using local SQLite file cis_audit.db")
    return "sqlite:///./cis_audit.db"


def _uses_ephemeral_storage(url) -> bool:
    """True when the SQLite file lives somewhere a restart or redeploy wipes."""
    if not url.drivername.startswith("sqlite"):
        return False
    if not url.database or url.database == ":memory:":
        return True
    path = Path(url.database).resolve()
    temp_dirs = {Path("/tmp").resolve(), Path(tempfile.gettempdir()).resolve()}
    return any(temp_dir in path.parents for temp_dir in temp_dirs)


DATABASE_URL = _resolve_database_url()
_url = make_url(DATABASE_URL)
is_sqlite = _url.drivername.startswith("sqlite")
is_postgres = _url.drivername.startswith("postgresql")
is_ephemeral = _uses_ephemeral_storage(_url)

if is_sqlite:
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
elif is_postgres:
    connect_args = {"connect_timeout": 10}
    if "pooler" in (_url.host or ""):
        # PgBouncer-style poolers reject startup options and server-side prepared statements.
        connect_args["prepare_threshold"] = None
    else:
        connect_args["options"] = "-c statement_timeout=30000"
    # NullPool: free-tier databases allow few connections and drop idle ones.
    engine = create_engine(DATABASE_URL, poolclass=NullPool, connect_args=connect_args)
else:
    raise RuntimeError(f"Unsupported database type '{_url.drivername}'. Use PostgreSQL or SQLite.")

logger.info("Database: %s", _url.render_as_string(hide_password=True))

if is_ephemeral and IS_PRODUCTION:
    logger.critical(
        "DATA LOSS WARNING: the database is a temporary file. Every account, device and scan "
        "is deleted whenever this service restarts. Set DATABASE_URL to a PostgreSQL database."
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """Yield a session and always close it when the request ends."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_connection():
    """Return (success, message)."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "Database connection successful"
    except Exception as exc:
        return False, f"Database connection failed: {exc}"


test_connection.__test__ = False  # keep pytest from collecting this helper


def run_migrations():
    """Bring the database to the newest schema. Safe when several servers start at once."""
    config = Config(str(Path(__file__).with_name("alembic.ini")))
    with engine.begin() as connection:
        if is_postgres:
            connection.execute(text("SELECT pg_advisory_xact_lock(7246513)"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
