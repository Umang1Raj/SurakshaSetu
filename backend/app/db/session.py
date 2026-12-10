"""Lazy engine setup and request-scoped SQLAlchemy sessions."""

from __future__ import annotations

from functools import lru_cache
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


def create_engine_for_url(database_url: str) -> Engine:
    """Create an engine without connecting or creating a local database file."""
    options: dict[str, object] = {"pool_pre_ping": True}
    if database_url.startswith("sqlite:"):
        options["connect_args"] = {"check_same_thread": False}
        if database_url.rstrip("/").endswith(":memory:"):
            options["poolclass"] = StaticPool

    engine = create_engine(database_url, **options)
    if database_url.startswith("sqlite:"):

        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection: object, connection_record: object) -> None:
            del connection_record
            cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the configured engine, constructing it only when requested."""
    return create_engine_for_url(get_settings().database_url)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db_session() -> Generator[Session, None, None]:
    """FastAPI dependency that always closes the request's session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
