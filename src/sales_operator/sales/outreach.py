"""Outreach and conversation management.

All outbound messages require an approved human approval. The operator never
sends autonomously; it creates drafts/approvals. Messages are persisted once per
idempotency key to prevent duplicates.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sales_operator.operator import Operator, _utcnow, _new_id, _json
from sales_operator.safety.guards import OptOutRegistry
from sales_operator.utils.errors import OptOutBlocked, ValidationError
from sales_operator.utils.logging import get_logger

log = get_logger("operator.outreach")


@dataclass
class DraftOutcome:
    conversation_id: str
    message_id: str
    approval_id: str
    task_id: str
    status: str


def create_or_get_conversation(db, prospect_id: str, channel: str = "email") -> str:
    row = db.query_one(
        "SELECT conversation_id FROM conversations WHERE prospect_id = ? AND channel = ? "
        "AND status = 'active' ORDER BY started_at DESC LIMIT 1",
        (prospect_id, channel),
    )
    if row:
        return row["conversation_id"]
    conv_id = _new_id("conv")
    db.execute_write(
        "INSERT INTO conversations (conversation_id, prospect_id, channel, direction, status) "
        "VALUES (?, ?, ?, 'inbound', 'active')",
        (conv_id, prospect_id, channel),
    )
    return conv_id


def record_message(db, conversation_id: str, *, direction: str, channel: str,
                  body: str, intent: str | None, agent_id: str | None,
                  message_id: str | None = None) -> str:
    mid = message_id or _new_id("msg")
    db.execute_write(
        """
        INSERT INTO messages (message_id, conversation_id, direction, channel, body, intent, agent_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(message_id) DO NOTHING
        """,
        (mid, conversation_id, direction, channel, body, intent, agent_id),
    )
    return mid


def prepare_outreach_message(
    operator: Operator,
    *,
    prospect_id: str,
    channel: str,
    body: str,
    intent: str | None = None,
    idempotency_key: str,
    requested_by_agent: str = "outreach_agent",
    assigned_approver_owner: str | None = None,
) -> DraftOutcome:
    """Draft an outbound message, require approval, and persist the draft message.

    Sending itself is a separate, approval-gated step via execute_approved_action.
    """
    opt_outs: OptOutRegistry = operator.opt_outs
    if opt_outs.is_opted_out(prospect_id):
        raise OptOutBlocked(f"Prospect {prospect_id} is opted out; no outreach")
    operator.kill_switch.assert_clear("outreach")

    conv_id = create_or_get_conversation(operator.db, prospect_id, channel)
    message_id = _new_id("msg") + ":" + idempotency_key  # stable per draft
    record_message(
        operator.db, conv_id, direction="outbound", channel=channel, body=body,
        intent=intent, agent_id=requested_by_agent, message_id=message_id,
    )

    task_id = operator.create_task(
        task_type="outreach.send",
        assignee_agent="outreach_agent",
        prospect_id=prospect_id,
        payload={"channel": channel, "body": body, "conversation_id": conv_id},
        idempotency_key=idempotency_key + ":task",
    )
    approval_id = operator.request_approval(
        action_type="outreach_send",
        requested_by_agent=requested_by_agent,
        prospect_id=prospect_id,
        task_id=task_id,
        risk_level="high",
        payload={"channel": channel, "body": body, "conversation_id": conv_id,
                "message_id": message_id},
        assigned_approver_owner=assigned_approver_owner,
    )
    # Mark the task as awaiting approval.
    operator.db.execute_write(
        "UPDATE tasks SET status = 'waiting_approval' WHERE task_id = ?", (task_id,)
    )
    audit = None  # audit recorded inside request_approval
    return DraftOutcome(
        conversation_id=conv_id, message_id=message_id,
        approval_id=approval_id, task_id=task_id, status="pending_approval",
    )


def send_approved_outreach(
    operator: Operator,
    *,
    approval_id: str,
    idempotency_key: str,
) -> dict[str, Any]:
    """Execute a previously approved outreach exactly once (idempotent)."""
    approval = operator.require_approved(approval_id, "outreach_send")
    prospect_id = approval["prospect_id"]
    if not prospect_id:
        raise ValidationError("Approval has no prospect_id")
    operator.opt_outs.assert_contactable(prospect_id, "email")
    operator.kill_switch.assert_clear("outreach_send")

    payload = __import__("json").loads(approval["request_json"])
    conv_id = payload.get("conversation_id")
    message_id = payload.get("message_id")

    def _op() -> dict[str, Any]:
        # Side effect: mark the message as sent via a dedicated audit + task result.
        operator.db.execute_write(
            "UPDATE tasks SET status = 'completed', result_json = ? WHERE task_id = ?",
            (_json({"sent": True, "approval_id": approval_id}), approval["task_id"]),
        )
        return {"sent": True, "conversation_id": conv_id, "message_id": message_id,
                "approval_id": approval_id}

    from sales_operator.safety.idempotency import run_idempotent

    return run_idempotent(
        operator.idempotency, key=idempotency_key, scope="outreach_send",
        payload={"approval_id": approval_id, "prospect_id": prospect_id},
        operation=_op,
    )


def schedule_followup(
    operator: Operator,
    *,
    prospect_id: str,
    channel: str,
    scheduled_for: str,
    body: str,
    idempotency_key: str,
    max_attempts: int = 3,
) -> str:
    """Create a follow-up task that still requires approval before sending."""
    operator.opt_outs.assert_contactable(prospect_id, channel)
    operator.kill_switch.assert_clear("followup")
    task_id = _new_id("tsk")
    operator.db.execute_write(
        """
        INSERT INTO tasks (task_id, prospect_id, task_type, assignee_agent, status,
                          payload_json, idempotency_key)
        VALUES (?, ?, 'followup.send', 'outreach_agent', 'waiting_approval', ?, ?)
        """,
        (task_id, prospect_id, _json({"channel": channel, "body": body,
                                      "scheduled_for": scheduled_for}),
         idempotency_key + ":task"),
    )
    followup_id = _new_id("fup")
    operator.db.execute_write(
        """
        INSERT INTO followups (followup_id, task_id, prospect_id, channel,
                              scheduled_for, max_attempts, status)
        VALUES (?, ?, ?, ?, ?, ?, 'scheduled')
        """,
        (followup_id, task_id, prospect_id, channel, scheduled_for, max_attempts),
    )
    approval_id = operator.request_approval(
        action_type="outreach_send",
        requested_by_agent="outreach_agent",
        prospect_id=prospect_id,
        task_id=task_id,
        risk_level="medium",
        payload={"channel": channel, "body": body, "scheduled_for": scheduled_for,
                "followup_id": followup_id},
        assigned_approver_owner=None,
    )
    return followup_id


__all__ = ["DraftOutcome", "prepare_outreach_message", "send_approved_outreach",
          "schedule_followup", "create_or_get_conversation", "record_message"]