"""Schema migrations. Each migration is idempotent and applied in order.

Migrations run inside a single transaction per file. Schema version is stored in
``schema_migrations``. The schema is designed for persistence of: prospects,
organizations, contacts, products/offers, conversations, tasks/follow-ups,
pipeline/pilots, approvals, audit events, agent decisions, and idempotency keys.
"""

from __future__ import annotations

import sqlite3
from typing import Iterable

from sales_operator.database.connection import Database

SCHEMA_VERSION = "1"


MIGRATIONS: list[tuple[str, str]] = [
    (
        "001_core_schema",
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );

        CREATE TABLE IF NOT EXISTS owners (
            owner_id TEXT PRIMARY KEY,
            full_name TEXT NOT NULL,
            email TEXT,
            role TEXT NOT NULL,
            is_authorized_approver INTEGER NOT NULL DEFAULT 0 CHECK (is_authorized_approver IN (0,1)),
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );

        CREATE TABLE IF NOT EXISTS organizations (
            organization_id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            segment TEXT,
            region TEXT,
            website TEXT,
            notes TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );

        CREATE TABLE IF NOT EXISTS prospects (
            prospect_id TEXT PRIMARY KEY,
            organization_id TEXT REFERENCES organizations(organization_id),
            full_name TEXT NOT NULL,
            title TEXT,
            email TEXT,
            phone TEXT,
            source TEXT,
            status TEXT NOT NULL DEFAULT 'new'
                CHECK (status IN ('new','researching','qualified','disqualified','unresponsive','customer','lost','opted_out')),
            score INTEGER,
            owner_id TEXT REFERENCES owners(owner_id),
            do_not_contact INTEGER NOT NULL DEFAULT 0 CHECK (do_not_contact IN (0,1)),
            opted_out_at TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );
        CREATE INDEX IF NOT EXISTS idx_prospects_status ON prospects(status);
        CREATE INDEX IF NOT EXISTS idx_prospects_org ON prospects(organization_id);

        CREATE TABLE IF NOT EXISTS contacts (
            contact_id TEXT PRIMARY KEY,
            prospect_id TEXT NOT NULL REFERENCES prospects(prospect_id) ON DELETE CASCADE,
            full_name TEXT NOT NULL,
            title TEXT,
            email TEXT,
            role_type TEXT NOT NULL DEFAULT 'other'
                CHECK (role_type IN ('decision_maker','champion','influencer','blocker','researcher','other')),
            is_authorized_decision_maker INTEGER NOT NULL DEFAULT 0 CHECK (is_authorized_decision_maker IN (0,1)),
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );
        CREATE INDEX IF NOT EXISTS idx_contacts_prospect ON contacts(prospect_id);

        CREATE TABLE IF NOT EXISTS products (
            product_id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            summary TEXT NOT NULL,
            claim_status TEXT NOT NULL CHECK (claim_status IN ('verified','prototype','assumption','untested')),
            capabilities_json TEXT NOT NULL DEFAULT '[]',
            limitations_json TEXT NOT NULL DEFAULT '[]',
            evidence_json TEXT NOT NULL DEFAULT '[]',
            pricing_note TEXT,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );

        CREATE TABLE IF NOT EXISTS offers (
            offer_id TEXT PRIMARY KEY,
            product_id TEXT NOT NULL REFERENCES products(product_id),
            prospect_id TEXT REFERENCES prospects(prospect_id),
            title TEXT NOT NULL,
            rationale TEXT NOT NULL,
            price_cad INTEGER,
            validity_days INTEGER NOT NULL DEFAULT 30,
            requires_approval INTEGER NOT NULL DEFAULT 1 CHECK (requires_approval IN (0,1)),
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );

        CREATE TABLE IF NOT EXISTS conversations (
            conversation_id TEXT PRIMARY KEY,
            prospect_id TEXT NOT NULL REFERENCES prospects(prospect_id),
            channel TEXT NOT NULL CHECK (channel IN ('email','call','meeting','in_person','demo')),
            direction TEXT NOT NULL CHECK (direction IN ('inbound','outbound')),
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active','paused','closed_won','closed_lost','opted_out')),
            started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            ended_at TEXT
        );

        CREATE TABLE IF NOT EXISTS messages (
            message_id TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
            direction TEXT NOT NULL CHECK (direction IN ('inbound','outbound')),
            channel TEXT NOT NULL,
            body TEXT NOT NULL,
            intent TEXT,
            agent_id TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );
        CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, created_at);

        CREATE TABLE IF NOT EXISTS pipeline (
            prospect_id TEXT PRIMARY KEY REFERENCES prospects(prospect_id) ON DELETE CASCADE,
            stage TEXT NOT NULL DEFAULT 'qualify'
                CHECK (stage IN ('research','qualified','outreach_pending','in_conversation','follow_up',
                                'pilot','proposal','won','lost','disqualified')),
            deal_value_cad INTEGER,
            next_action TEXT,
            next_action_at TEXT,
            updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );

        CREATE TABLE IF NOT EXISTS pilots (
            pilot_id TEXT PRIMARY KEY,
            prospect_id TEXT NOT NULL REFERENCES prospects(prospect_id),
            product_id TEXT NOT NULL REFERENCES products(product_id),
            status TEXT NOT NULL DEFAULT 'proposed'
                CHECK (status IN ('proposed','approved','active','paused','completed','cancelled')),
            start_date TEXT,
            end_date TEXT,
            success_criteria TEXT,
            approval_id TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );

        CREATE TABLE IF NOT EXISTS tasks (
            task_id TEXT PRIMARY KEY,
            prospect_id TEXT REFERENCES prospects(prospect_id),
            conversation_id TEXT REFERENCES conversations(conversation_id),
            task_type TEXT NOT NULL,
            assignee_agent TEXT NOT NULL,
            assignee_owner TEXT,
            status TEXT NOT NULL DEFAULT 'open'
                CHECK (status IN ('open','in_progress','waiting_approval','completed','cancelled','failed')),
            priority TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('low','normal','high','urgent')),
            due_at TEXT,
            idempotency_key TEXT UNIQUE,
            payload_json TEXT NOT NULL DEFAULT '{}',
            result_json TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            completed_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
        CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due_at);

        CREATE TABLE IF NOT EXISTS followups (
            followup_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL UNIQUE REFERENCES tasks(task_id) ON DELETE CASCADE,
            prospect_id TEXT NOT NULL REFERENCES prospects(prospect_id),
            channel TEXT NOT NULL CHECK (channel IN ('email','call','meeting')),
            scheduled_for TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 3,
            status TEXT NOT NULL DEFAULT 'scheduled'
                CHECK (status IN ('scheduled','sent','skipped','opted_out','failed','cancelled')),
            last_error TEXT,
            sent_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_followups_due ON followups(status, scheduled_for);

        CREATE TABLE IF NOT EXISTS approvals (
            approval_id TEXT PRIMARY KEY,
            action_type TEXT NOT NULL,
            prospect_id TEXT REFERENCES prospects(prospect_id),
            task_id TEXT REFERENCES tasks(task_id),
            request_json TEXT NOT NULL,
            risk_level TEXT NOT NULL CHECK (risk_level IN ('low','medium','high','critical')),
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending','approved','rejected','expired','cancelled','completed')),
            requested_by_agent TEXT NOT NULL,
            requested_by_owner TEXT,
            assigned_approver_owner TEXT,
            decision_owner_owner TEXT,
            decision_json TEXT,
            decided_at TEXT,
            expires_at TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );
        CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals(status);

        CREATE TABLE IF NOT EXISTS agent_decisions (
            decision_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            task_id TEXT REFERENCES tasks(task_id),
            prospect_id TEXT REFERENCES prospects(prospect_id),
            decision_type TEXT NOT NULL,
            input_json TEXT NOT NULL DEFAULT '{}',
            output_json TEXT NOT NULL DEFAULT '{}',
            rationale TEXT,
            model TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );

        CREATE TABLE IF NOT EXISTS audit_events (
            event_id TEXT PRIMARY KEY,
            occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            actor_type TEXT NOT NULL,
            actor_id TEXT,
            action TEXT NOT NULL,
            entity_type TEXT,
            entity_id TEXT,
            outcome TEXT NOT NULL,
            detail_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_events(entity_type, entity_id);
        CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_events(occurred_at);

        CREATE TABLE IF NOT EXISTS idempotency_keys (
            key TEXT PRIMARY KEY,
            scope TEXT NOT NULL,
            request_hash TEXT NOT NULL,
            response_json TEXT,
            status TEXT NOT NULL CHECK (status IN ('in_progress','completed','failed')),
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            completed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS failures (
            failure_id TEXT PRIMARY KEY,
            task_id TEXT REFERENCES tasks(task_id),
            scope TEXT NOT NULL,
            error_code TEXT NOT NULL,
            message TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 1,
            retryable INTEGER NOT NULL DEFAULT 1 CHECK (retryable IN (0,1)),
            resolved_at TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        );

        CREATE TABLE IF NOT EXISTS agent_registry (
            agent_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            responsibilities_json TEXT NOT NULL DEFAULT '[]',
            permissions_json TEXT NOT NULL DEFAULT '[]',
            denied_permissions_json TEXT NOT NULL DEFAULT '[]',
            autonomy_level TEXT NOT NULL DEFAULT 'supervised',
            requires_approval_json TEXT NOT NULL DEFAULT '[]'
        );

        CREATE TABLE IF NOT EXISTS kill_switch (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            active INTEGER NOT NULL DEFAULT 0,
            set_by TEXT,
            reason TEXT,
            set_at TEXT
        );
        INSERT OR IGNORE INTO kill_switch (id, active) VALUES (1, 0);
        """
    ),
    (
        "002_agent_memory_week_index",
        """
        CREATE TABLE IF NOT EXISTS memory_index (
            week INTEGER NOT NULL,
            prospect_id TEXT NOT NULL,
            summary TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            PRIMARY KEY (week, prospect_id)
        );
        """
    ),
]


def apply_migrations(db: sqlite3.Connection | Database) -> list[str]:
    """Apply all pending migrations in order. Returns applied version names."""
    conn = db.conn if isinstance(db, Database) else db
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT "
        "(strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
    )
    applied: list[str] = []
    for version, sql in MIGRATIONS:
        row = conn.execute("SELECT 1 FROM schema_migrations WHERE version = ?", (version,)).fetchone()
        if row is not None:
            continue
        conn.execute("BEGIN IMMEDIATE")
        try:
            for stmt in _split_sql(sql):
                conn.execute(stmt)
            conn.execute(
                "INSERT INTO schema_migrations (version) VALUES (?)", (version,)
            )
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.OperationalError:
                pass
            raise
        applied.append(version)
    return applied


def _split_sql(sql: str) -> list[str]:
    """Split a migration script into individual statements (no semicolons in strings)."""
    import re

    # Strip line comments, then split on ';' at end of a line/statement.
    lines = [ln for ln in sql.splitlines() if not ln.strip().startswith("--")]
    cleaned = "\n".join(lines)
    # Simple splitter: statements separated by ';' outside of quotes.
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(cleaned):
        ch = cleaned[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                # handle escaped '' inside single quotes
                if i + 1 < len(cleaned) and cleaned[i + 1] == quote:
                    buf.append(cleaned[i + 1])
                    i += 2
                    continue
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
                buf.append(ch)
            elif ch == ";":
                parts.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return [p for p in parts if p]


def migrations() -> Iterable[tuple[str, str]]:
    return iter(MIGRATIONS)