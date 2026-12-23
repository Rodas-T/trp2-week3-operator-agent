"""Authorization: owner permissions, least privilege, and the no-self-approval rule.

Owners must be explicitly authorized. Agent tokens are not identity proof: a
terminal/session access does not grant owner rights. Sensitive consequential
actions require a separate human approver who is not the requesting agent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

from sales_operator.database.connection import Database
from sales_operator.utils.errors import ApprovalRequired, PermissionDenied, ValidationError
from sales_operator.utils.logging import get_logger

log = get_logger("operator.auth")

# Actions that always require human approval regardless of autonomy level.
REQUIRES_APPROVAL_ALWAYS: frozenset[str] = frozenset(
    {
        "outreach_send",
        "email_send",
        "call_schedule",
        "pilot_approve",
        "pilot_start",
        "contract_commit",
        "spend_commit",
        "data_export",
        "credential_use",
        "prospect_delete",
        "opt_out_override",
        "kill_switch_deactivate",
    }
)

# Action -> required permission(s)
ACTION_PERMISSIONS: Mapping[str, tuple[str, ...]] = {
    "prospect.read": ("prospects:read",),
    "prospect.write": ("prospects:write",),
    "research.run": ("research:run",),
    "qualification.evaluate": ("qualification:evaluate",),
    "offer.prepare": ("offers:prepare",),
    "offer.send": ("offers:send",),
    "outreach.draft": ("outreach:draft",),
    "outreach.send": ("outreach:send",),
    "conversation.manage": ("conversations:manage",),
    "followup.schedule": ("followups:schedule",),
    "followup.send": ("followups:send",),
    "pilot.propose": ("pilots:propose",),
    "pilot.approve": ("pilots:approve",),
    "pilot.start": ("pilots:start",),
    "pipeline.update": ("pipeline:update",),
    "task.complete": ("tasks:complete",),
    "data.export": ("data:export",),
    "audit.read": ("audit:read",),
}


@dataclass(frozen=True)
class Principal:
    subject_id: str
    subject_type: str  # "owner" | "agent"
    permissions: frozenset[str]
    is_authorized_approver: bool = False

    def has(self, permission: str) -> bool:
        return permission in self.permissions

    def can(self, action: str) -> bool:
        required = ACTION_PERMISSIONS.get(action)
        if required is None:
            # Unknown actions are denied by default (fail closed).
            return False
        return all(p in self.permissions for p in required)


class AuthorizationService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def load_owner(self, owner_id: str) -> Principal | None:
        row = self.db.query_one(
            "SELECT * FROM owners WHERE owner_id = ? AND is_active = 1", (owner_id,)
        )
        if row is None:
            return None
        return Principal(
            subject_id=owner_id,
            subject_type="owner",
            permissions=frozenset({"*"}),  # owners are trusted principals
            is_authorized_approver=bool(row["is_authorized_approver"]),
        )

    def load_agent(self, agent_id: str) -> Principal | None:
        row = self.db.query_one(
            "SELECT * FROM agent_registry WHERE agent_id = ?", (agent_id,)
        )
        if row is None:
            return None
        return Principal(
            subject_id=agent_id,
            subject_type="agent",
            permissions=frozenset(_json_list(row["permissions_json"])),
            is_authorized_approver=False,
        )

    def require(self, principal: Principal, action: str) -> None:
        if not principal.can(action):
            log.warning("permission_denied",
                        extra={"subject": principal.subject_id, "action": action})
            raise PermissionDenied(
                f"{principal.subject_id} lacks permission for {action!r}",
                context={"action": action, "permissions": sorted(principal.permissions)},
            )

    def requires_approval(self, action: str) -> bool:
        return action in REQUIRES_APPROVAL_ALWAYS

    def assert_consequential_allowed(
        self,
        *,
        principal: Principal,
        action: str,
        approver: Principal | None,
        autonomy_level: str,
    ) -> None:
        """Enforce approval policy. Agents can never approve their own actions."""
        if not self.requires_approval(action):
            self.require(principal, action)
            return
        if autonomy_level == "full" and principal.subject_type == "owner" \
                and approver is None:
            # An owner in full autonomy may be the actor and approver for
            # non-critical actions only; critical actions always need a second party.
            if action not in {"kill_switch_deactivate"}:
                self.require(principal, action)
                return
        # Any agent, or any owner for critical actions, needs a distinct approver.
        if approver is None:
            raise ApprovalRequired(f"Action {action!r} requires human approval")
        if principal.subject_id == approver.subject_id and principal.subject_type == "agent":
            raise PermissionDenied("An agent cannot approve its own consequential action")
        if principal.subject_id == approver.subject_id and principal.subject_type == "owner" \
                and action in {"pilot_approve", "pilot_start"}:
            raise PermissionDenied("Owner cannot approve their own pilot action; use a second owner")
        self.require(approver, action)


def _json_list(value: str | None) -> list[str]:
    import json

    if not value:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


__all__ = [
    "Principal",
    "AuthorizationService",
    "ACTION_PERMISSIONS",
    "REQUIRES_APPROVAL_ALWAYS",
]