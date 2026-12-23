"""Tests: database, migrations, audit, recovery."""

from __future__ import annotations

import sqlite3

import pytest

from sales_operator.audit.log import record, verify_chain
from sales_operator.database import init_database, prepare_database
from sales_operator.database.migrations import apply_migrations
from sales_operator.utils.errors import IntegrityError_


def test_migrations_apply_idempotently(settings):
    from sales_operator.database.connection import Database
    db = Database(settings.database_path)
    applied = apply_migrations(db)
    assert "001_core_schema" in applied
    # Second run applies nothing.
    again = apply_migrations(db)
    assert again == []
    db.close()


def test_audit_append_only_and_chain_valid(db):
    e1 = record(db, actor_type="test", action="test.action", outcome="success", entity_id="x1")
    e2 = record(db, actor_type="test", action="test.action", outcome="success", entity_id="x2")
    assert e1 and e2
    assert verify_chain(db)
    rows = db.query("SELECT * FROM audit_events ORDER BY occurred_at")
    assert len(rows) == 2


def test_init_recovery_reports_ok(settings):
    db = init_database(settings)
    report = prepare_database(settings)
    assert report["ok"] is True
    assert report["integrity"] == "ok"
    db.close()


def test_integrity_check_detects_corruption(settings):
    db = init_database(settings)
    db.close()
    # Corrupt the file header to trigger an integrity error.
    settings.database_path.write_bytes(b"NOTASQLITE" + settings.database_path.read_bytes()[10:])
    from sales_operator.database.connection import Database

    broken = Database(settings.database_path)
    with pytest.raises(IntegrityError_):
        prepare_database(settings)
    broken.close()


def test_transaction_rollback(db):
    with pytest.raises(RuntimeError):
        with db.transaction():
            db.execute_write("INSERT INTO owners (owner_id, full_name, role) VALUES ('o1','X','CEO')")
            raise RuntimeError("boom")
    assert db.query_one("SELECT * FROM owners WHERE owner_id = 'o1'") is None