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

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
    pool_pre_ping=True,
)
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
