"""
Database engine, session, and helper.
Supports SQLite (dev/demo) and PostgreSQL (staging/production).

Phase 11 hardening:
- Connection pool tuning for PostgreSQL
- create_db_and_tables skipped in production (Alembic handles it)
- Session auto-rollback on exception
"""
import logging
from contextlib import contextmanager

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, SQLModel, create_engine, text

from config import settings
from errors import APIError, ErrorCode

logger = logging.getLogger(__name__)

# Build engine kwargs based on DB type
_connect_args: dict = {}
_engine_kwargs: dict = {
    "echo": False,
    "pool_pre_ping": True,
    "hide_parameters": True,  # error messages go to the logs and to Sentry
}

if settings.is_sqlite:
    # Wait for a concurrent writer to finish; the default gives up after 5 seconds.
    _connect_args = {"check_same_thread": False, "timeout": 30}
else:
    # Phase 11: PostgreSQL connection pool tuning
    _engine_kwargs.update({
        "pool_size": 10,
        "max_overflow": 20,
        "pool_timeout": 30,
        "pool_recycle": 1800,  # recycle connections every 30 min
    })

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    **_engine_kwargs,
)


def create_db_and_tables():
    """Create all tables. Used in dev/test; Alembic migrations handle production."""
    if settings.is_production:
        logger.info("Production mode — skipping create_all (Alembic handles schema)")
        return
    # Import all models so their metadata is registered
    import models  # noqa: F401 — side-effect: registers all table metadata
    with engine.begin() as connection:
        # Uvicorn starts several workers at once; let one create the tables while the rest wait.
        lock = "BEGIN IMMEDIATE" if settings.is_sqlite else "SELECT pg_advisory_xact_lock(7215001)"
        connection.execute(text(lock))
        SQLModel.metadata.create_all(connection)


def get_session():
    """FastAPI dependency — yields a DB session, commits or rolls back on exit."""
    with Session(engine) as session:
        yield session


def run_update(session: Session, statement) -> int:
    """Run an UPDATE inside the caller's transaction. Returns how many rows matched."""
    return session.execute(statement).rowcount


@contextmanager
def one_at_a_time(session: Session):
    """Two clicks adding the same row: the second is told to try again, which then updates it."""
    try:
        yield
    except IntegrityError:
        session.rollback()
        raise APIError(ErrorCode.CONFLICT, "That was just changed. Please try again.", 409) from None
