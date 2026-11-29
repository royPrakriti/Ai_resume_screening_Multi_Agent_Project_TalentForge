"""Database connection setup (SQLAlchemy + PostgreSQL)."""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# The engine manages a pool of connections to PostgreSQL.
# pool_pre_ping checks a connection is still alive before using it.
engine = create_engine(
    settings.DATABASE_URL,
    pool_size=settings.DB_POOL_SIZE,
    pool_pre_ping=True,
)

# A factory for database sessions. Each request or background task opens its own session.
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    """Parent class for all SQLAlchemy models (added in Phase 3)."""


def check_database_connection() -> bool:
    """Return True if PostgreSQL answers a simple query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
