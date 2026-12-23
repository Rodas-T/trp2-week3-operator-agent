"""Audit logging: append-only event records written in the same transaction as
the action they describe where possible. Audit events are never updated or
deleted through the public API.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any, Mapping

from sales_operator.database.connection import Database
from sales_operator.utils.logging import get_logger, redact

log = get_logger("operator.audit")


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _is_in_transaction(conn: sqlite3.Connection) -> bool:
    return bool(getattr(conn, "_operator_tx_active", False))


def record(
    db: Database,
    *,
    actor_type: str,
    action: str,
    outcome: str,
    actor_id: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    detail: Mapping[str, Any] | None = None,
) -> str:
    """Append an audit event. Returns the event id.

    Callers that use ``Database.transaction`` should call this inside the
    transaction so the audit row commits atomically with the action.
    """
    event_id = _new_id("evt")
    detail_json = json.dumps(redact(dict(detail or {})), ensure_ascii=False, default=str)
    db.execute_write(
        """
        INSERT INTO audit_events
            (event_id, actor_type, actor_id, action, entity_type, entity_id, outcome, detail_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event_id,
            actor_type,
            actor_id,
            action,
            entity_type,
            entity_id,
            outcome,
            detail_json,
        ),
    )
    log.info(
        "audit",
        extra={
            "event_id": event_id,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "action": action,
            "outcome": outcome,
        },
    )
    return event_id


def query(
    db: Database,
    *,
    entity_type: str | None = None,
    entity_id: str | None = None,
    action: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if entity_type:
        clauses.append("entity_type = ?")
        params.append(entity_type)
    if entity_id:
        clauses.append("entity_id = ?")
        params.append(entity_id)
    if action:
        clauses.append("action = ?")
        params.append(action)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    rows = db.query(
        f"SELECT * FROM audit_events {where} ORDER BY occurred_at DESC, event_id DESC LIMIT ?",
        params,
    )
    return [dict(r) for r in rows]


def events_for(db: Database, entity_type: str, entity_id: str) -> list[dict[str, Any]]:
    return query(db, entity_type=entity_type, entity_id=entity_id, limit=500)


def verify_chain(db: Database) -> bool:
    """Audit log integrity check: ids unique and all detail JSON parses."""
    rows = db.query("SELECT event_id, detail_json FROM audit_events")
    ids: set[str] = set()
    for row in rows:
        if row["event_id"] in ids:
            return False
        ids.add(row["event_id"])
        try:
            json.loads(row["detail_json"])
        except json.JSONDecodeError:
            return False
    return True


__all__ = ["record", "query", "events_for", "verify_chain"]