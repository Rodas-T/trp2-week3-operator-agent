"""Pilot and delivery coordination.

Pilots are proposed with explicit success criteria. Approval and start require
human approval. No spend or contract commitment is made by agents.
"""

from __future__ import annotations

from typing import Any

from sales_operator.operator import Operator, _new_id, _json
from sales_operator.utils.errors import ValidationError
from sales_operator.utils.logging import get_logger

log = get_logger("operator.pilots")


def propose_pilot(
    operator: Operator,
    *,
    prospect_id: str,
    product_id: str,
    success_criteria: str,
    start_date: str | None = None,
    end_date: str | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    if not success_criteria.strip():
        raise ValidationError("Pilot success_criteria must not be empty")
    pilot_id = _new_id("pil")
    operator.db.execute_write(
        """
        INSERT INTO pilots (pilot_id, prospect_id, product_id, status, start_date,
                           end_date, success_criteria)
        VALUES (?, ?, ?, 'proposed', ?, ?, ?)
        ON CONFLICT(pilot_id) DO NOTHING
        """,
        (pilot_id, prospect_id, product_id, start_date, end_date, success_criteria),
    )
    approval_id = operator.request_approval(
        action_type="pilot_approve",
        requested_by_agent="pilot_agent",
        prospect_id=prospect_id,
        risk_level="high",
        payload={"pilot_id": pilot_id, "product_id": product_id,
                "success_criteria": success_criteria},
    )
    log.info("pilot_proposed", extra={"pilot_id": pilot_id, "approval_id": approval_id})
    return {"pilot_id": pilot_id, "approval_id": approval_id, "status": "proposed"}


def approve_and_start_pilot(operator: Operator, *, approval_id: str) -> dict[str, Any]:
    approval = operator.require_approved(approval_id, "pilot_approve")
    payload = __import__("json").loads(approval["request_json"])
    pilot_id = payload.get("pilot_id")
    row = operator.db.query_one("SELECT * FROM pilots WHERE pilot_id = ?", (pilot_id,))
    if row is None:
        raise ValidationError(f"Unknown pilot {pilot_id}")
    operator.db.execute_write(
        "UPDATE pilots SET status = 'active' WHERE pilot_id = ? AND status = 'proposed'",
        (pilot_id,),
    )
    operator.db.execute_write(
        "UPDATE approvals SET status = 'completed' WHERE approval_id = ?", (approval_id,)
    )
    return {"pilot_id": pilot_id, "status": "active", "approval_id": approval_id}


def update_pilot_status(operator: Operator, *, pilot_id: str, status: str,
                        note: str | None = None) -> dict[str, Any]:
    allowed = {"proposed", "approved", "active", "paused", "completed", "cancelled"}
    if status not in allowed:
        raise ValidationError(f"Invalid pilot status {status!r}")
    operator.db.execute_write(
        "UPDATE pilots SET status = ? WHERE pilot_id = ?",
        (status, pilot_id),
    )
    log.info("pilot_status_updated", extra={"pilot_id": pilot_id, "status": status})
    return {"pilot_id": pilot_id, "status": status, "note": note}


__all__ = ["propose_pilot", "approve_and_start_pilot", "update_pilot_status"]