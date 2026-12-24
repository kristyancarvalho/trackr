from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker


def database_url() -> str:
    explicit_url = os.environ.get("TRACKR_DATABASE_URL")
    if explicit_url:
        return explicit_url
    data_dir = Path(os.environ.get("TRACKR_DATA_DIR", "/data"))
    return f"sqlite:///{data_dir / 'trackr.sqlite3'}"


def create_database_engine(url: str | None = None) -> Engine:
    resolved_url = url or database_url()
    engine = create_engine(
        resolved_url,
        connect_args={"check_same_thread": False} if resolved_url.startswith("sqlite") else {},
        pool_pre_ping=True,
    )
    if resolved_url.startswith("sqlite"):
        event.listen(engine, "connect", configure_sqlite_connection)
    return engine


def configure_sqlite_connection(connection: Any, record: Any) -> None:
    if isinstance(connection, sqlite3.Connection):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_session(factory: sessionmaker[Session]) -> Iterator[Session]:
    with factory() as session:
        yield session
