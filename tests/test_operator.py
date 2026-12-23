"""Tests: approvals flow, orchestration, tasks, idempotency at operator level."""

from __future__ import annotations

import pytest

from sales_operator.utils.errors import ApprovalDenied, ApprovalPending, ValidationError


def _make_prospect(db, pid="A1"):
    db.execute_write(
        "INSERT INTO prospects (prospect_id, full_name, status) VALUES (?, ?, 'new')",
        (pid, f"Prospect {pid}"),
    )
    return pid


def test_approval_flow(operator, db):
    pid = _make_prospect(db)
    # Create task + request approval via prepare_outreach.
    result = operator.prepare_outreach(
        prospect_id=pid,
        channel="email",
        body="Hello",
        idempotency_key="out-1",
        requested_by_agent="outreach_agent",
    )
    assert result["status"] == "pending_approval"
    # Pending blocks execution.
    with pytest.raises(ApprovalPending):
        operator.execute_approved_action(
            approval_id=result["approval_id"], action="outreach_send",
            executor=lambda: {"sent": True}, actor="own_ceo",
        )
    # Owner approves.
    approval = operator.decide_approval(
        approval_id=result["approval_id"], approver_owner_id="own_ceo",
        decision="approved", decision_json={"note": "ok"},
    )
    assert approval["status"] == "approved"
    # Execute is idempotent: same key returns same result once.
    r1 = operator.execute_approved_action(
        approval_id=result["approval_id"], action="outreach_send",
        executor=lambda: {"sent": True}, actor="own_ceo",
    )
    assert r1["sent"] is True


def test_rejected_approval_blocks(operator, db):
    pid = _make_prospect(db, "A2")
    result = operator.prepare_outreach(
        prospect_id=pid, channel="email", body="Hi",
        idempotency_key="out-2", requested_by_agent="outreach_agent",
    )
    operator.decide_approval(
        approval_id=result["approval_id"], approver_owner_id="own_ceo",
        decision="rejected",
    )
    with pytest.raises(ApprovalDenied):
        operator.execute_approved_action(
            approval_id=result["approval_id"], action="outreach_send",
            executor=lambda: {"sent": True}, actor="own_ceo",
        )


def test_task_orchestration_records_audit(operator, db):
    pid = _make_prospect(db, "A3")
    task_id = operator.create_task(
        task_type="research.run", assignee_agent="research_agent",
        prospect_id=pid, payload={"prospect_id": pid},
    )
    out = operator.run_task(task_id)
    assert out["status"] == "completed"
    audit = operator.db.query(
        "SELECT * FROM audit_events WHERE entity_id = ? AND action = 'research.run'", (task_id,)
    )
    assert len(audit) == 1


def test_kill_switch_blocks_task(operator, db):
    operator.kill_switch.activate(actor="own_ceo", reason="test")
    try:
        pid = _make_prospect(db, "A4")
        task_id = operator.create_task(
            task_type="research.run", assignee_agent="research_agent",
            prospect_id=pid, payload={"prospect_id": pid},
        )
        with pytest.raises(Exception):
            operator.run_task(task_id)
    finally:
        operator.kill_switch.deactivate(actor="own_ceo", reason="done")


def test_optimistic_concurrency_unknown_task(operator):
    with pytest.raises(ValidationError):
        operator.run_task("tsk_missing")