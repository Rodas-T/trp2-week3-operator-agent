"""Agent definitions: roles, responsibilities, permissions and limits.

Five agents only, each with a distinct mandate:
- research_agent      -> prospect research and qualification (no outbound)
- sales_strategy_agent-> offer preparation and positioning (no send)
- outreach_agent      -> conversation management and follow-up drafts (send needs approval)
- pilot_agent         -> pilot and delivery coordination (approve/start needs approval)
- account_agent       -> account management, retention, expansion signals

Agents may not approve their own consequential actions, and terminal access is
not treated as owner identity.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

AGENT_IDS = (
    "research_agent",
    "sales_strategy_agent",
    "outreach_agent",
    "pilot_agent",
    "account_agent",
)


@dataclass(frozen=True)
class AgentSpec:
    agent_id: str
    name: str
    role: str
    responsibilities: tuple[str, ...]
    permissions: tuple[str, ...]
    denied_permissions: tuple[str, ...]
    autonomy_level: str
    requires_approval_for: tuple[str, ...]
    max_actions_per_run: int = 10
    description: str = ""


AGENT_SPECS: dict[str, AgentSpec] = {
    "research_agent": AgentSpec(
        agent_id="research_agent",
        name="Research & Qualification Agent",
        role="Research prospects, build account context, qualify opportunity fit",
        responsibilities=(
            "Research public/organisational context from provided inputs only.",
            "Score qualification using documented criteria; never invent facts.",
            "Flag missing evidence and recommend next research step.",
            "Draft nothing outbound; no messages sent.",
        ),
        permissions=("prospects:read", "prospects:write", "research:run", "qualification:evaluate"),
        denied_permissions=("outreach:send", "followups:send", "pilots:start", "data:export"),
        autonomy_level="supervised",
        requires_approval_for=("offer.send", "outreach.send"),
        max_actions_per_run=15,
        description="Inbound research and qualification only.",
    ),
    "sales_strategy_agent": AgentSpec(
        agent_id="sales_strategy_agent",
        name="Sales Strategy & Offer Agent",
        role="Prepare evidence-based offers and positioning",
        responsibilities=(
            "Map prospect needs to verified product capabilities only.",
            "Produce offer drafts with rationale and explicit limitations.",
            "Never state unverified product claims or final pricing without evidence.",
            "No direct sending; offers require owner review.",
        ),
        permissions=("offers:prepare", "offers:send", "pipeline:update"),
        denied_permissions=("outreach:send", "followups:send", "pilots:approve", "pilots:start"),
        autonomy_level="supervised",
        requires_approval_for=("offer.send", "outreach.send", "pilot.approve"),
        max_actions_per_run=10,
        description="Offer preparation; send requires approval.",
    ),
    "outreach_agent": AgentSpec(
        agent_id="outreach_agent",
        name="Outreach & Conversation Agent",
        role="Manage conversations and follow-up scheduling",
        responsibilities=(
            "Draft replies and follow-ups from approved context and tone rules.",
            "Track objections and route to appropriate human/agent.",
            "Enforce opt-outs and do-not-contact before any action.",
            "Sending and calls require human approval.",
        ),
        permissions=("outreach:draft", "outreach:send", "conversations:manage",
                     "followups:schedule", "followups:send", "tasks:complete"),
        denied_permissions=("offers:send", "pilots:approve", "pilots:start", "data:export"),
        autonomy_level="supervised",
        requires_approval_for=("outreach.send", "followups:send", "call_schedule"),
        max_actions_per_run=12,
        description="Conversation management; all sends require approval.",
    ),
    "pilot_agent": AgentSpec(
        agent_id="pilot_agent",
        name="Pilot & Delivery Coordination Agent",
        role="Propose, track and coordinate pilots",
        responsibilities=(
            "Define pilot scope, success criteria and risks.",
            "Track pilot status and follow-up needs.",
            "Recommend go/no-go; never approve, start or commit spend alone.",
            "No contracts or spend commitments.",
        ),
        permissions=("pilots:propose", "pipeline:update", "tasks:complete"),
        denied_permissions=("outreach:send", "offers:send", "data:export"),
        autonomy_level="supervised",
        requires_approval_for=("pilot.approve", "pilot.start", "spend_commit"),
        max_actions_per_run=10,
        description="Pilot proposal/tracking; approval and start require humans.",
    ),
    "account_agent": AgentSpec(
        agent_id="account_agent",
        name="Follow-up & Account Management Agent",
        role="Account management, retention and expansion signals",
        responsibilities=(
            "Maintain account context and memory across weeks.",
            "Identify retention/expansion risks and propose next actions.",
            "Schedule follow-ups with human approval for sends.",
            "No unilateral contract or spend commitments.",
        ),
        permissions=("followups:schedule", "followups:send", "pipeline:update", "tasks:complete"),
        denied_permissions=("outreach:send", "pilots:start", "data:export"),
        autonomy_level="supervised",
        requires_approval_for=("outreach.send", "followups:send", "spend_commit"),
        max_actions_per_run=10,
        description="Account management; sends require approval.",
    ),
}


def get_agent_spec(agent_id: str) -> AgentSpec:
    try:
        return AGENT_SPECS[agent_id]
    except KeyError as exc:
        raise ValueError(f"Unknown agent_id {agent_id!r}") from exc


def all_agent_specs() -> list[AgentSpec]:
    return [AGENT_SPECS[a] for a in AGENT_IDS]


def seed_agents(db) -> None:
    """Persist the agent registry (idempotent)."""
    import json

    for spec in all_agent_specs():
        db.execute_write(
            """
            INSERT INTO agent_registry
                (agent_id, name, role, responsibilities_json, permissions_json,
                 denied_permissions_json, autonomy_level, requires_approval_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(agent_id) DO NOTHING
            """,
            (
                spec.agent_id,
                spec.name,
                spec.role,
                json.dumps(list(spec.responsibilities)),
                json.dumps(list(spec.permissions)),
                json.dumps(list(spec.denied_permissions)),
                spec.autonomy_level,
                json.dumps(list(spec.requires_approval_for)),
            ),
        )


__all__ = ["AgentSpec", "AGENT_SPECS", "AGENT_IDS", "get_agent_spec", "all_agent_specs", "seed_agents"]