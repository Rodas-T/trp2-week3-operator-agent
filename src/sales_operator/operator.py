"""Task orchestration, approvals workflow, and the Operator service.

The Operator coordinates agents, enforces permissions/approvals/kill switch/opt-outs,
and records everything in SQLite with idempotency.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from sales_operator.agents.registry import get_agent_spec, seed_agents
from sales_operator.agents.runtime import AgentContext, AgentResult, run_agent
from sales_operator.audit.log import record as audit_record
from sales_operator.config import Settings
from sales_operator.database.connection import Database
from sales_operator.llm.provider import ChatModel, build_model
from sales_operator.safety.authorization import (
    ACTION_PERMISSIONS,
    REQUIRES_APPROVAL_ALWAYS,
    AuthorizationService,
    Principal,
)
from sales_operator.safety.guards import KillSwitch, OptOutRegistry
from sales_operator.safety.idempotency import IdempotencyStore, RetryPolicy, run_idempotent
from sales_operator.utils.errors import (
    ApprovalDenied,
    ApprovalPending,
    ApprovalRequired,
    KillSwitchActive,
    OptOutBlocked,
    PermissionDenied,
    ValidationError,
)
from sales_operator.utils.logging import configure_logging, get_logger

log = get_logger("operator.operator")


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _json(value: Any) -> str:
    return json.dumps(value, default=str)


@dataclass
class OperatorConfig:
    settings: Settings
    db: Database
    auth: AuthorizationService
    kill_switch: KillSwitch
    opt_outs: OptOutRegistry
    idempotency: IdempotencyStore
    retry: RetryPolicy
    model: ChatModel
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)


class Operator:
    def __init__(self, settings: Settings, db: Database | None = None,
                 model: ChatModel | None = None) -> None:
        self.settings = settings
        self.db = db or Database(settings.database_path)
        self.auth = AuthorizationService(self.db)
        self.kill_switch = KillSwitch(self.db, settings.kill_switch_file)
        self.opt_outs = OptOutRegistry(self.db)
        self.idempotency = IdempotencyStore(self.db)
        self.retry = RetryPolicy(max_attempts=3, base_delay=0.2, max_delay=2.0)
        self.model = model or build_model(settings.model_provider, settings.model_name)
        seed_agents(self.db)
        configure_logging("INFO")
        self._approver_cache: dict[str, Principal] = {}

    # ---------- approvals ----------
    def request_approval(
        self,
        *,
        action_type: str,
        requested_by_agent: str,
        prospect_id: str | None = None,
        task_id: str | None = None,
        risk_level: str = "medium",
        payload: dict[str, Any] | None = None,
        assigned_approver_owner: str | None = None,
        ttl_minutes: int = 120,
    ) -> str:
        if action_type not in REQUIRES_APPROVAL_ALWAYS and action_type not in ACTION_PERMISSIONS:
            raise ValidationError(f"Unknown approval action {action_type!r}")
        approval_id = _new_id("appr")
        expires = (_utcnow_dt() + timedelta(minutes=ttl_minutes)).isoformat(timespec="seconds")
        self.db.execute_write(
            """
            INSERT INTO approvals
                (approval_id, action_type, prospect_id, task_id, request_json, risk_level,
                 status, requested_by_agent, assigned_approver_owner, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)
            """,
            (
                approval_id, action_type, prospect_id, task_id, _json(payload or {}),
                risk_level, requested_by_agent, assigned_approver_owner, expires,
            ),
        )
        audit_record(
            self.db, actor_type="agent", actor_id=requested_by_agent,
            action="approval.requested", outcome="pending",
            entity_type="approval", entity_id=approval_id,
            detail={"action_type": action_type, "risk_level": risk_level,
                    "prospect_id": prospect_id, "payload": payload or {}},
        )
        return approval_id

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        row = self.db.query_one("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,))
        return dict(row) if row else None

    def decide_approval(
        self,
        *,
        approval_id: str,
        approver_owner_id: str,
        decision: str,  # "approved" | "rejected"
        decision_json: dict[str, Any] | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        """Record a human decision. Only an active, authorized owner may decide."""
        approver = self.auth.load_owner(approver_owner_id)
        if approver is None:
            raise PermissionDenied(f"Owner {approver_owner_id} not found or inactive")
        approval = self.get_approval(approval_id)
        if approval is None:
            raise ValidationError(f"Unknown approval {approval_id}")
        if approval["status"] != "pending":
            raise ValidationError(f"Approval {approval_id} is not pending ({approval['status']})")
        if datetime.fromisoformat(approval["expires_at"]) < _utcnow_dt():
            self.db.execute_write(
                "UPDATE approvals SET status = 'expired' WHERE approval_id = ?", (approval_id,)
            )
            raise ValidationError(f"Approval {approval_id} expired")
        new_status = "approved" if decision == "approved" else "rejected"
        self.db.execute_write(
            """
            UPDATE approvals
               SET status = ?, decision_json = ?, decided_at = ?, decision_owner_owner = ?,
                   decision_json = COALESCE(?, decision_json)
             WHERE approval_id = ?
            """,
            (new_status, _json(decision_json or {}), _utcnow(), approver_owner_id,
             _json({"note": note} if note else None), approval_id),
        )
        audit_record(
            self.db, actor_type="owner", actor_id=approver_owner_id,
            action="approval.decided", outcome=new_status,
            entity_type="approval", entity_id=approval_id,
            detail={"decision": decision, "note": note, "action_type": approval["action_type"]},
        )
        return self.get_approval(approval_id)  # type: ignore[return-value]

    def require_approved(self, approval_id: str, action: str) -> dict[str, Any]:
        approval = self.get_approval(approval_id)
        if approval is None:
            raise ValidationError(f"Unknown approval {approval_id}")
        if approval["status"] != "approved":
            if approval["status"] == "pending":
                raise ApprovalPending(f"Approval {approval_id} pending")
            if approval["status"] == "rejected":
                raise ApprovalDenied(f"Approval {approval_id} rejected")
            raise ValidationError(f"Approval {approval_id} is {approval['status']}")
        if approval["action_type"] != action:
            raise ValidationError(
                f"Approval {approval_id} is for {approval['action_type']}, not {action}"
            )
        return approval

    # ---------- tasks / actions ----------
    def create_task(
        self,
        *,
        task_type: str,
        assignee_agent: str,
        prospect_id: str | None = None,
        payload: dict[str, Any] | None = None,
        priority: str = "normal",
        due_at: str | None = None,
        idempotency_key: str | None = None,
    ) -> str:
        task_id = _new_id("tsk")
        self.db.execute_write(
            """
            INSERT INTO tasks
                (task_id, prospect_id, task_type, assignee_agent, priority, due_at,
                 idempotency_key, payload_json, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open')
            """,
            (task_id, prospect_id, task_type, assignee_agent, priority, due_at,
             idempotency_key, _json(payload or {})),
        )
        return task_id

    def run_task(self, task_id: str) -> dict[str, Any]:
        task = self.db.query_one("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
        if task is None:
            raise ValidationError(f"Unknown task {task_id}")
        if task["status"] in {"completed", "cancelled"}:
            return {"task_id": task_id, "status": task["status"]}
        agent_id = task["assignee_agent"]
        principal = self.auth.load_agent(agent_id)
        if principal is None:
            raise ValidationError(f"No agent registry entry for {agent_id}")
        ctx = AgentContext(self.db, self.auth, principal, self.settings)
        payload = json.loads(task["payload_json"])
        try:
            self.kill_switch.assert_clear(f"task:{task_id}")
            result: AgentResult = run_agent(agent_id, ctx, payload)
        except (KillSwitchActive, OptOutBlocked):
            self.db.execute_write(
                "UPDATE tasks SET status = 'failed', result_json = ? WHERE task_id = ?",
                (_json({"error": str(type(result) if 'result' in locals() else "blocked")}), task_id),
            )
            raise
        except Exception as exc:
            self._record_failure(task_id, "task", exc)
            self.db.execute_write(
                "UPDATE tasks SET status = 'failed' WHERE task_id = ?", (task_id,)
            )
            raise
        self.db.execute_write(
            "UPDATE tasks SET status = 'completed', result_json = ? WHERE task_id = ?",
            (_json(result.output), task_id),
        )
        audit_record(
            self.db, actor_type="agent", actor_id=agent_id, action=result.audit_action,
            outcome=result.status, entity_type="task", entity_id=task_id,
            detail=result.output,
        )
        return {"task_id": task_id, "agent_id": agent_id, "status": result.status,
                "output": result.output}

    def _record_failure(self, task_id: str, scope: str, exc: Exception) -> None:
        self.db.execute_write(
            """
            INSERT INTO failures (failure_id, task_id, scope, error_code, message, retryable)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (_new_id("flt"), task_id, scope, getattr(exc, "code", "ERROR"),
             str(exc), 1 if type(exc).__name__ in {"ModelUnavailable", "TimeoutError"} else 0),
        )

    # ---------- orchestrate a bounded job ----------
    def orchestrate(
        self,
        *,
        agent_id: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
        scope: str = "orchestrate",
        max_actions: int | None = None,
    ) -> dict[str, Any]:
        self.kill_switch.assert_clear(f"orchestrate:{agent_id}")
        principal = self.auth.load_agent(agent_id)
        if principal is None:
            raise ValidationError(f"Unknown agent {agent_id}")
        spec = get_agent_spec(agent_id)
        limit = max_actions or spec.max_actions_per_run

        def _op() -> dict[str, Any]:
            ctx = AgentContext(self.db, self.auth, principal, self.settings)
            result = run_agent(agent_id, ctx, payload)
            # Idempotency completion is handled by run_idempotent wrapper below.
            return {"agent_id": agent_id, "status": result.status, "output": result.output}

        if idempotency_key:
            return run_idempotent(
                self.idempotency, key=idempotency_key, scope=scope, payload=payload, operation=_op
            )
        return self.retry.run(_op, label=f"{agent_id}:{idempotency_key or 'inline'}")

    # ---------- external actions (always approval-gated) ----------
    def prepare_outreach(
        self,
        *,
        prospect_id: str,
        channel: str,
        body: str,
        idempotency_key: str,
        requested_by_agent: str = "outreach_agent",
        assigned_approver_owner: str | None = None,
    ) -> dict[str, Any]:
        """Create a draft task + approval; never sends automatically."""
        self.opt_outs.assert_contactable(prospect_id, channel)
        self.kill_switch.assert_clear("outreach")
        task_id = self.create_task(
            task_type="outreach.send",
            assignee_agent="outreach_agent",
            prospect_id=prospect_id,
            payload={"channel": channel, "body": body},
            idempotency_key=idempotency_key + ":task",
        )
        approval_id = self.request_approval(
            action_type="outreach_send",
            requested_by_agent=requested_by_agent,
            prospect_id=prospect_id,
            task_id=task_id,
            risk_level="high",
            payload={"channel": channel, "body": body, "prospect_id": prospect_id},
            assigned_approver_owner=assigned_approver_owner,
        )
        audit_record(
            self.db, actor_type="agent", actor_id=requested_by_agent,
            action="outreach.approved_requested", outcome="pending",
            entity_type="task", entity_id=task_id,
            detail={"approval_id": approval_id, "channel": channel},
        )
        return {"task_id": task_id, "approval_id": approval_id, "status": "pending_approval"}

    def execute_approved_action(
        self,
        *,
        approval_id: str,
        action: str,
        executor: Callable[[], dict[str, Any]],
        actor: str,
    ) -> dict[str, Any]:
        """Execute a previously approved action. Requires an approved, matching approval."""
        approval = self.require_approved(approval_id, action)
        self.kill_switch.assert_clear(action)
        # Opt-out re-check immediately before the side effect.
        if action in {"outreach_send", "followup_send"} and approval.get("prospect_id"):
            self.opt_outs.assert_contactable(approval["prospect_id"], "email")
        result = executor()
        self.db.execute_write(
            "UPDATE approvals SET status = 'completed' WHERE approval_id = ?", (approval_id,)
        )
        audit_record(
            self.db, actor_type="owner", actor_id=approval["decision_owner_owner"] or actor,
            action=action, outcome="success", entity_type="approval",
            entity_id=approval_id, detail={"executed_by": actor, "result": result},
        )
        return result


def _utcnow_dt() -> datetime:
    return datetime.now(timezone.utc)


class _Unused(Exception):
    pass


__all__ = ["Operator", "OperatorConfig"]