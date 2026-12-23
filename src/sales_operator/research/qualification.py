"""Prospect research and qualification with explicit, bounded criteria.

All inputs are supplied data. The research agent never invents facts, endpoint
behaviour, or customer records. Qualification returns a status and missing evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sales_operator.utils.errors import ValidationError
from sales_operator.utils.logging import get_logger

log = get_logger("operator.research")

# Documented qualification rubric: explicit signals and hard stops.
QUALIFICATION_CRITERIA: dict[str, str] = {
    "has_organization": "Prospect belongs to a real organisation with a stated need.",
    "has_contact": "A reachable, authorized contact is identified.",
    "has_problem": "A concrete business problem or goal is described.",
    "has_budget_signal": "There is a budget or funding signal (not proof of ability to pay).",
    "has_timeline": "A plausible decision timeline exists.",
    "no_opt_out": "Prospect is not opted out / do-not-contact.",
}


@dataclass(frozen=True)
class Qualification:
    prospect_id: str
    status: str  # qualified | nurture | disqualified | insufficient_evidence
    score: int
    matched: tuple[str, ...]
    missing: tuple[str, ...]
    reasons: tuple[str, ...]


def qualify(prospect: dict[str, Any], supplied_facts: dict[str, Any] | None = None) -> Qualification:
    """Qualify a prospect from supplied facts only.

    ``supplied_facts`` must contain evidence fields; missing evidence yields
    insufficient_evidence rather than a guess.
    """
    facts = supplied_facts or {}
    matched: list[str] = []
    missing: list[str] = []

    if facts.get("has_organization") or prospect.get("organization_id"):
        matched.append("has_organization")
    else:
        missing.append("has_organization")

    if facts.get("has_contact") or prospect.get("email"):
        matched.append("has_contact")
    else:
        missing.append("has_contact")

    if facts.get("has_problem"):
        matched.append("has_problem")
    else:
        missing.append("has_problem")

    if facts.get("has_budget_signal"):
        matched.append("has_budget_signal")
    else:
        missing.append("has_budget_signal")

    if facts.get("has_timeline"):
        matched.append("has_timeline")
    else:
        missing.append("has_timeline")

    if prospect.get("do_not_contact"):
        missing.append("no_opt_out")
        return Qualification(
            prospect_id=prospect["prospect_id"], status="disqualified", score=0,
            matched=tuple(matched), missing=tuple(missing),
            reasons=("do_not_contact or opted out; no outreach permitted",),
        )

    score = len(matched)
    if score >= 4 and not missing:
        status = "qualified"
    elif score >= 2:
        status = "nurture"
    else:
        status = "insufficient_evidence"

    return Qualification(
        prospect_id=prospect["prospect_id"],
        status=status,
        score=score,
        matched=tuple(matched),
        missing=tuple(missing),
        reasons=(f"{score}/5 criteria evidenced",) if missing else ("fully qualified",),
    )


def record_qualification(db, prospect_id: str, result: Qualification) -> None:
    from sales_operator.utils.logging import get_logger

    log.info("qualification_recorded",
             extra={"prospect_id": prospect_id, "status": result.status,
                    "score": result.score, "missing": list(result.missing)})
    db.execute_write(
        """
        INSERT INTO agent_decisions
            (decision_id, agent_id, prospect_id, decision_type, input_json, output_json, rationale)
        VALUES (?, 'research_agent', ?, 'qualification', ?, ?, ?)
        """,
        (
            f"dec_{_new_hex()}", prospect_id,
            _json({"prospect_id": prospect_id}),
            _json({"status": result.status, "score": result.score,
                   "matched": list(result.matched), "missing": list(result.missing)}),
            "; ".join(result.reasons),
        ),
    )
    # Update prospect status conservatively.
    status_map = {
        "qualified": "qualified",
        "nurture": "researching",
        "insufficient_evidence": "researching",
        "disqualified": "disqualified",
    }
    db.execute_write(
        "UPDATE prospects SET status = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') "
        "WHERE prospect_id = ?",
        (status_map.get(result.status, "researching"), prospect_id),
    )


def _new_hex() -> str:
    import uuid

    return uuid.uuid4().hex[:16]


def _json(value: Any) -> str:
    import json

    return json.dumps(value, default=str)


__all__ = ["Qualification", "qualify", "record_qualification", "QUALIFICATION_CRITERIA"]