"""SQLite engine, session factory and transaction helpers."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from src.database.models import Base
from src.utils.config import load_config

_engines: dict[str, Engine] = {}
_session_factories: dict[int, sessionmaker[Session]] = {}


def _escape_pragma_value(value: str) -> str:
    return value.replace("'", "''")


def get_engine(db_path: str | None = None) -> Engine:
    """Return a cached SQLite engine for ``db_path`` (default: ``DB_PATH``)."""
    config = load_config()
    path = (db_path or config.db_path).strip()

    engine = _engines.get(path)
    if engine is not None:
        return engine

    if path != ":memory:":
        Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        f"sqlite:///{path}",
        connect_args={"check_same_thread": False},
    )

    key = config.db_encryption_key
    if key:
        # Requires an encryption-capable driver (e.g. SQLCipher); stock sqlite3
        # silently ignores the pragma.
        @event.listens_for(engine, "connect")
        def _set_encryption_key(dbapi_connection, _record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute(f"PRAGMA key = '{_escape_pragma_value(key)}'")
            cursor.close()

    _engines[path] = engine
    return engine


def init_db(engine: Engine | None = None) -> Engine:
    """Create all tables and return the engine used."""
    engine = engine or get_engine()
    Base.metadata.create_all(engine)
    return engine


def get_session(engine: Engine | None = None) -> Session:
    """Return a new session from the cached sessionmaker for ``engine``."""
    engine = engine or get_engine()
    factory = _session_factories.get(id(engine))
    if factory is None:
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        _session_factories[id(engine)] = factory
    return factory()


@contextmanager
def session_scope(engine: Engine | None = None) -> Iterator[Session]:
    """Commit on success, roll back on error, always close."""
    session = get_session(engine)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
