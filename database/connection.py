"""Database engine, session management, and declarative base."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from core.config import get_settings


class Base(DeclarativeBase):
    """SQLAlchemy 2.x declarative base for all relational tables."""


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create SQLAlchemy engine supporting PostgreSQL and SQLite fallback."""
    url = database_url or get_settings().database_url
    connect_args: dict[str, object] = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    engine = create_engine(
        url,
        echo=False,
        future=True,
        pool_pre_ping=not url.startswith("sqlite"),
        connect_args=connect_args,
    )

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: object, _connection_record: object) -> None:
            cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()

    return engine


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine(database_url: str | None = None) -> Engine:
    """Return cached singleton engine or create one for an explicit URL."""
    global _engine, _session_factory
    if database_url is not None:
        return create_db_engine(database_url)
    if _engine is None:
        _engine = create_db_engine()
        _session_factory = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    return _engine


def get_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    """Return sessionmaker bound to configured engine."""
    global _session_factory
    if database_url is not None:
        eng = create_db_engine(database_url)
        return sessionmaker(bind=eng, autoflush=False, autocommit=False)
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope(database_url: str | None = None) -> Generator[Session, None, None]:
    """Transactional context manager for service and script DB operations."""
    factory = get_session_factory(database_url)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(database_url: str | None = None) -> None:
    """Create all database tables if they do not exist (used in local dev/tests)."""
    from database import models  # noqa: F401

    engine = get_engine(database_url)
    Base.metadata.create_all(bind=engine)
