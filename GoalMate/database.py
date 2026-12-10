from pathlib import Path
import os
import re

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent
_configured_database_url = os.getenv("DATABASE_URL", "").strip()
if not _configured_database_url and os.getenv("VERCEL"):
    raise RuntimeError("DATABASE_URL must be configured on Vercel; SQLite is only the local fallback.")


def normalize_database_url(database_url: str) -> str:
    """Use psycopg 3 for standard PostgreSQL URLs from managed providers."""
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return database_url


SQLALCHEMY_DATABASE_URL = normalize_database_url(
    _configured_database_url or f"sqlite:///{BASE_DIR / 'goalmate.db'}"
)
IS_SQLITE = SQLALCHEMY_DATABASE_URL.startswith("sqlite:")
if os.getenv("VERCEL") and IS_SQLITE:
    raise RuntimeError("DATABASE_URL must point to PostgreSQL on Vercel.")

engine_options = {
    "connect_args": {"check_same_thread": False} if IS_SQLITE else {},
    "pool_pre_ping": True,
}
if not IS_SQLITE:
    # Keep warm Vercel instances to one pooled connection and avoid bursty
    # serverless fan-out exhausting the managed database connection limit.
    engine_options.update(pool_size=1, max_overflow=0, pool_timeout=10, pool_recycle=300)
engine = create_engine(SQLALCHEMY_DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


class DatabaseConnectionError(RuntimeError):
    """Raised when the configured database cannot be reached."""


def check_database_connection(bind=engine) -> None:
    """Open a short-lived connection and report a credential-safe error."""
    try:
        with bind.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        original = getattr(exc, "orig", None)
        detail = str(original or exc)
        # Drivers normally omit credentials, but redact URL-shaped text as a
        # guard against a provider including a connection string in its error.
        detail = re.sub(
            r"(postgres(?:ql)?(?:\+[^:/@]+)?://[^:/@]+:)[^@/\s]+@",
            r"\1***@",
            detail,
            flags=re.IGNORECASE,
        )
        raise DatabaseConnectionError(
            "Database connection failed. Check DATABASE_URL, the provider's "
            f"network/SSL settings, and that the database is available. ({type(exc).__name__}: {detail})"
        ) from exc

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
