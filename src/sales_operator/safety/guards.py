"""Kill switch, opt-outs, and do-not-contact enforcement.

The kill switch is a file plus a database flag. Either one active stops all
autonomous outbound/consequential actions. It never blocks read-only queries or
the owner's explicit manual control.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sales_operator.database.connection import Database
from sales_operator.utils.errors import KillSwitchActive, OptOutBlocked, ValidationError
from sales_operator.utils.logging import get_logger

log = get_logger("operator.safety")


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class KillSwitchState:
    active: bool
    set_by: str | None
    reason: str | None
    set_at: str | None
    source: str  # "file" | "database" | "none"


class KillSwitch:
    """Global kill switch backed by a file and a DB row (OR semantics)."""

    def __init__(self, db: Database, flag_file: Path) -> None:
        self.db = db
        self.flag_file = Path(flag_file)

    def _file_active(self) -> tuple[bool, str | None, str | None]:
        if not self.flag_file.exists():
            return False, None, None
        try:
            raw = self.flag_file.read_text(encoding="utf-8").strip()
        except OSError:
            log.warning("kill_switch_file_unreadable", extra={"path": str(self.flag_file)})
            return True, "unknown", "unreadable"
        if raw.lower() in {"1", "true", "yes", "on"}:
            return True, None, raw or None
        return False, None, raw or None

    def get_state(self) -> KillSwitchState:
        file_active, set_by, reason = self._file_active()
        row = self.db.query_one("SELECT * FROM kill_switch WHERE id = 1")
        db_active = bool(row and row["active"]) if row else False
        active = file_active or db_active
        source = "file" if file_active else ("database" if db_active else "none")
        return KillSwitchState(
            active=active,
            set_by=set_by or (row["set_by"] if row else None),
            reason=reason or (row["reason"] if row else None),
            set_at=(row["set_at"] if row else None),
            source=source,
        )

    def assert_clear(self, action: str = "autonomous_action") -> None:
        state = self.get_state()
        if state.active:
            log.warning("kill_switch_blocked", extra={"action": action, "source": state.source})
            raise KillSwitchActive(f"Kill switch active ({state.source}); {action} blocked")

    def activate(self, *, actor: str, reason: str) -> None:
        self.db.execute_write(
            """
            UPDATE kill_switch
               SET active = 1, set_by = ?, reason = ?, set_at = ?
             WHERE id = 1
            """,
            (actor, reason, _utcnow()),
        )
        self.flag_file.parent.mkdir(parents=True, exist_ok=True)
        self.flag_file.write_text(f"active\nset_by={actor}\nreason={reason}\n", encoding="utf-8")
        log.critical("kill_switch_activated", extra={"actor": actor, "reason": reason})

    def deactivate(self, *, actor: str, reason: str) -> None:
        self.db.execute_write(
            """
            UPDATE kill_switch
               SET active = 0, set_by = ?, reason = ?, set_at = ?
             WHERE id = 1
            """,
            (actor, reason, _utcnow()),
        )
        if self.flag_file.exists():
            self.flag_file.unlink(missing_ok=True)
        log.warning("kill_switch_deactivated", extra={"actor": actor, "reason": reason})


class OptOutRegistry:
    """Enforces do-not-contact and opt-out at the prospect and contact level."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def is_opted_out(self, prospect_id: str) -> bool:
        row = self.db.query_one(
            "SELECT do_not_contact, opted_out_at, status FROM prospects WHERE prospect_id = ?",
            (prospect_id,),
        )
        if row is None:
            return False
        if row["do_not_contact"]:
            return True
        if row["opted_out_at"]:
            return True
        if row["status"] in {"opted_out", "unsubscribed"}:
            return True
        return False

    def assert_contactable(self, prospect_id: str, channel: str) -> None:
        if self.is_opted_out(prospect_id):
            log.warning("opt_out_blocked", extra={"prospect_id": prospect_id, "channel": channel})
            raise OptOutBlocked(f"Prospect {prospect_id} is opted out / do-not-contact")

    def record_opt_out(
        self,
        *,
        prospect_id: str,
        channel: str,
        reason: str,
        actor: str,
    ) -> None:
        self.db.execute_write(
            """
            UPDATE prospects
               SET do_not_contact = 1, opted_out_at = ?, status = 'opted_out',
                   updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')
             WHERE prospect_id = ?
            """,
            (_utcnow(), prospect_id),
        )
        self.db.execute_write(
            "INSERT INTO audit_events (event_id, actor_type, actor_id, action, entity_type, entity_id, outcome, detail_json) "
            "VALUES (?, 'human', ?, 'opt_out_recorded', 'prospect', ?, 'success', ?)",
            (f"evt_{__import__('uuid').uuid4().hex[:16]}", actor, prospect_id,
             __import__("json").dumps({"channel": channel, "reason": reason})),
        )
        log.info("opt_out_recorded", extra={"prospect_id": prospect_id, "channel": channel})

    def suppress_email(self, email: str) -> None:
        """Suppress any prospect matching an email (case-insensitive)."""
        if not email:
            return
        self.db.execute_write(
            """
            UPDATE prospects SET do_not_contact = 1, opted_out_at = COALESCE(opted_out_at, ?),
                   status = 'opted_out'
             WHERE lower(email) = lower(?)
            """,
            (_utcnow(), email),
        )


def validate_contact_channels(channels: list[str]) -> list[str]:
    allowed = {"email", "call", "meeting", "in_person", "demo"}
    invalid = [c for c in channels if c not in allowed]
    if invalid:
        raise ValidationError(f"Unsupported contact channels: {invalid}")
    return channels


__all__ = [
    "KillSwitch",
    "KillSwitchState",
    "OptOutRegistry",
    "validate_contact_channels",
]