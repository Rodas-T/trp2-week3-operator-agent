"""SQLite persistence layer: connection handling, PRAGMAs and transactions."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator, Sequence

from sales_operator.config import Settings
from sales_operator.utils.errors import IntegrityError_


SCHEMA_VERSION = "1"


class Database:
    """Thin wrapper around a single SQLite connection with row access."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        for pragma in ("PRAGMA foreign_keys = ON", "PRAGMA busy_timeout = 5000"):
            try:
                self._conn.execute(pragma)
            except sqlite3.DatabaseError:
                pass
        try:
            self._conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.DatabaseError:
            pass
        try:
            self._conn.execute("PRAGMA synchronous = NORMAL")
        except sqlite3.DatabaseError:
            pass

    @property
    def conn(self) -> sqlite3.Connection:
        return self._conn

    def execute(self, sql: str, params: Sequence | Iterable = ()) -> sqlite3.Cursor:
        return self._conn.execute(sql, tuple(params))

    def query(self, sql: str, params: Sequence | Iterable = ()) -> list[sqlite3.Row]:
        return list(self._conn.execute(sql, tuple(params)))

    def query_one(self, sql: str, params: Sequence | Iterable = ()) -> sqlite3.Row | None:
        return self._conn.execute(sql, tuple(params)).fetchone()

    def execute_write(self, sql: str, params: Sequence | Iterable = ()) -> int:
        """Execute a write and return lastrowid. Caller wraps in transaction."""
        cur = self._conn.execute(sql, tuple(params))
        return int(cur.lastrowid or 0)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Immediate transaction; commits on success, rolls back on exception."""
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield self._conn
        except Exception:
            self._conn.execute("ROLLBACK")
            raise
        else:
            self._conn.execute("COMMIT")

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def open_database(settings: Settings) -> Database:
    return Database(settings.database_path)


def recover_database(db: Database) -> dict[str, object]:
    """Recover from an unclean shutdown: validate integrity and migrations.

    SQLite journals handle committed/uncommitted transactions automatically;
    this function verifies the file and applies any pending migrations.
    """
    result: dict[str, object] = {"ok": False, "integrity": None, "migrations_applied": []}
    row = db.query_one("PRAGMA integrity_check")
    result["integrity"] = row["integrity"] if row else None
    if result["integrity"] != "ok":
        raise IntegrityError_(f"SQLite integrity check failed: {result['integrity']}")
    from sales_operator.database.migrations import apply_migrations

    result["migrations_applied"] = apply_migrations(db)
    result["ok"] = True
    return result