"""Database helpers: open, migrate, recover."""

from __future__ import annotations

from pathlib import Path

from sales_operator.config import Settings
from sales_operator.database.connection import Database, open_database, recover_database
from sales_operator.utils.errors import IntegrityError_
from sales_operator.database.migrations import SCHEMA_VERSION, apply_migrations, migrations


def init_database(settings: Settings | Path | str) -> Database:
    """Open (creating if needed) and fully migrate the database."""
    if isinstance(settings, (str, Path)):
        settings = Settings(database_path=Path(settings))
    db = open_database(settings)
    apply_migrations(db)
    return db


def prepare_database(settings: Settings) -> dict[str, object]:
    """Open, migrate, and report recovery state. Safe to call on every start."""
    db = open_database(settings)
    try:
        integrity = db.query_one("PRAGMA integrity_check")
    except Exception as exc:
        db.close()
        raise IntegrityError_(f"SQLite integrity check failed: {exc}")
    applied = []
    if integrity and (dict(integrity).get("integrity_check") or list(integrity)[0]) == "ok":
        applied = apply_migrations(db)
    ok = bool(integrity and (dict(integrity).get("integrity_check") or list(integrity)[0]) == "ok")
    result = {
        "ok": ok,
        "path": str(settings.database_path),
        "schema_version": SCHEMA_VERSION,
        "migrations_applied": applied,
        "integrity": (dict(integrity).get("integrity_check") or list(integrity)[0]) if integrity else None,
    }
    if not ok:
        db.close()
        raise IntegrityError_(f"SQLite integrity check failed: {result['integrity']}")
    return result


__all__ = [
    "Database",
    "open_database",
    "recover_database",
    "init_database",
    "prepare_database",
    "apply_migrations",
    "migrations",
    "SCHEMA_VERSION",
]