"""Agent runtime modules: each exposes a bounded, permission-checked run()."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from sales_operator.agents.registry import AgentSpec, get_agent_spec
from sales_operator.safety.authorization import AuthorizationService, Principal
from sales_operator.utils.errors import PermissionDenied, ValidationError
from sales_operator.utils.logging import get_logger

log = get_logger("operator.agent")


@dataclass
class AgentResult:
    agent_id: str
    status: str  # "completed" | "blocked" | "failed"
    output: dict[str, Any]
    audit_action: str


class AgentContext:
    def __init__(self, db, auth: AuthorizationService, principal: Principal, settings) -> None:
        self.db = db
        self.auth = auth
        self.principal = principal
        self.settings = settings


def _require(ctx: AgentContext, action: str) -> None:
    ctx.auth.require(ctx.principal, action)


def run_research(ctx: AgentContext, payload: dict[str, Any]) -> AgentResult:
    _require(ctx, "research.run")
    prospect_id = payload.get("prospect_id")
    if not prospect_id:
        raise ValidationError("research requires prospect_id")
    row = ctx.db.query_one("SELECT * FROM prospects WHERE prospect_id = ?", (prospect_id,))
    if row is None:
        raise ValidationError(f"Unknown prospect {prospect_id}")
    return AgentResult(
        agent_id="research_agent",
        status="completed",
        output={
            "prospect_id": prospect_id,
            "qualification": "insufficient_evidence",
            "missing": ["organisation context", "decision process"],
            "note": "Draft research notes from supplied facts only; do not invent.",
        },
        audit_action="research.run",
    )


def run_sales_strategy(ctx: AgentContext, payload: dict[str, Any]) -> AgentResult:
    _require(ctx, "offer.prepare")
    product_id = payload.get("product_id")
    if not product_id:
        raise ValidationError("offer preparation requires product_id")
    product = ctx.db.query_one("SELECT * FROM products WHERE product_id = ? AND is_active = 1", (product_id,))
    if product is None:
        raise ValidationError(f"Unknown inactive product {product_id}")
    return AgentResult(
        agent_id="sales_strategy_agent",
        status="completed",
        output={
            "product_id": product_id,
            "claim_status": product["claim_status"],
            "offer_draft": "Evidence-based offer draft prepared; requires human review before send.",
        },
        audit_action="offer.prepare",
    )


def run_outreach(ctx: AgentContext, payload: dict[str, Any]) -> AgentResult:
    _require(ctx, "outreach.draft")
    prospect_id = payload.get("prospect_id")
    if not prospect_id:
        raise ValidationError("outreach requires prospect_id")
    return AgentResult(
        agent_id="outreach_agent",
        status="completed",
        output={
            "prospect_id": prospect_id,
            "draft": "Drafted reply/follow-up text; sending requires human approval.",
            "requires_approval": True,
        },
        audit_action="outreach.draft",
    )


def run_pilot(ctx: AgentContext, payload: dict[str, Any]) -> AgentResult:
    _require(ctx, "pilot.propose")
    prospect_id = payload.get("prospect_id")
    if not prospect_id:
        raise ValidationError("pilot proposal requires prospect_id")
    return AgentResult(
        agent_id="pilot_agent",
        status="completed",
        output={
            "prospect_id": prospect_id,
            "pilot_proposal": "Bounded pilot proposal with success criteria; approval and start require humans.",
        },
        audit_action="pilot.propose",
    )


def run_account(ctx: AgentContext, payload: dict[str, Any]) -> AgentResult:
    _require(ctx, "pipeline.update")
    prospect_id = payload.get("prospect_id")
    if not prospect_id:
        raise ValidationError("account review requires prospect_id")
    return AgentResult(
        agent_id="account_agent",
        status="completed",
        output={
            "prospect_id": prospect_id,
            "next_best_action": "Review account memory and propose a follow-up (send requires approval).",
        },
        audit_action="account.review",
    )


AGENT_RUNS: dict[str, Callable[[AgentContext, dict[str, Any]], AgentResult]] = {
    "research_agent": run_research,
    "sales_strategy_agent": run_sales_strategy,
    "outreach_agent": run_outreach,
    "pilot_agent": run_pilot,
    "account_agent": run_account,
}


def run_agent(agent_id: str, ctx: AgentContext, payload: dict[str, Any]) -> AgentResult:
    spec = get_agent_spec(agent_id)
    handler = AGENT_RUNS.get(agent_id)
    if handler is None:
        raise PermissionDenied(f"No handler for agent {agent_id}")
    # Enforce the agent's own denied permissions even if the principal has them.
    denied = set(spec.denied_permissions)
    for perm in denied:
        if perm in ctx.principal.permissions:
            log.error("agent_denied_permission_violation",
                      extra={"agent": agent_id, "permission": perm})
            raise PermissionDenied(f"Agent {agent_id} must not hold {perm}")
    return handler(ctx, payload)


__all__ = ["AgentResult", "AgentContext", "run_agent", "AGENT_RUNS"]