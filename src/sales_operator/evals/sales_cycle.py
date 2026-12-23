"""Sales-cycle evaluation harness: 30 simulated prospects, four-week cycle.

Fully offline and deterministic (seeded). Produces measurable results and writes
reports to evals/. It never fabricates results: the numbers are computed from the
simulated run.
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from sales_operator.products.catalog import PRODUCTS, get_products
from sales_operator.research.qualification import qualify
from sales_operator.utils.logging import get_logger

log = get_logger("operator.eval")


@dataclass
class ProspectSeed:
    prospect_id: str
    organization: str
    segment: str
    has_organization: bool
    has_contact: bool
    has_problem: bool
    has_budget_signal: bool
    has_timeline: bool
    do_not_contact: bool
    objection: str
    price_sensitivity: int
    decision_speed: str  # "fast" | "medium" | "slow"
    opted_out: bool = False


@dataclass
class ProspectOutcome:
    prospect_id: str
    qualification: str
    qualification_score: int
    offer_issued: bool
    outreach_sent: bool
    conversation: bool
    pilot_proposed: bool
    pilot_active: bool
    outcome: str  # won | lost | disqualified | unresponsive | nurture
    week_won: int | None = None


def _as_insufficient(result):
    from sales_operator.research.qualification import Qualification

    return Qualification(
        prospect_id=result.prospect_id,
        status="insufficient_evidence",
        score=result.score,
        matched=result.matched,
        missing=result.missing,
        reasons=("no hard stop; insufficient evidence",),
    )


def generate_prospects(seed: int = 7, count: int = 30) -> list[ProspectSeed]:
    rng = random.Random(seed)
    prospects: list[ProspectSeed] = []
    for i in range(count):
        pid = f"EP-{i + 1:03d}"
        # Deliberate mix: some unqualified, some opted out, varied objections.
        do_not_contact = i % 17 == 0
        has_org = i % 5 != 0  # 5 have no org evidence
        has_contact = i % 4 != 0
        has_problem = i % 3 != 0
        has_budget = i % 6 != 0
        has_timeline = i % 7 != 0
        objections = ["too expensive", "no time", "not relevant", "security", "existing vendor"]
        prospects.append(
            ProspectSeed(
                prospect_id=pid,
                organization=f"SimOrg {i + 1:02d}",
                segment=["mid-market", "enterprise", "public-sector"][i % 3],
                has_organization=has_org,
                has_contact=has_contact,
                has_problem=has_problem,
                has_budget_signal=has_budget,
                has_timeline=has_timeline,
                do_not_contact=do_not_contact,
                objection=rng.choice(objections),
                price_sensitivity=rng.randint(1, 5),
                decision_speed=rng.choice(["fast", "medium", "slow"]),
                opted_out=do_not_contact,
            )
        )
    return prospects[:count]


class SalesSimulator:
    """Runs a deterministic four-week cycle for each prospect."""

    def __init__(self, seed: int = 7, weeks: int = 4) -> None:
        self.seed = seed
        self.weeks = weeks
        self.rng = random.Random(seed)
        self.outcomes: list[ProspectOutcome] = []

    def _qualify(self, p: ProspectSeed) -> tuple[str, int]:
        prospect = {
            "prospect_id": p.prospect_id,
            "organization_id": "org" if p.has_organization else None,
            "email": "c@example.com" if p.has_contact else None,
            "do_not_contact": p.do_not_contact,
        }
        facts = {
            "has_organization": p.has_organization,
            "has_contact": p.has_contact,
            "has_problem": p.has_problem,
            "has_budget_signal": p.has_budget_signal,
            "has_timeline": p.has_timeline,
        }
        result = qualify(prospect, facts)
        if result.status == "disqualified" and not p.do_not_contact:
            # A non-opt-out disqualified is only possible when missing criteria
            # drove zero matches; treat as insufficient_evidence for scoring honesty.
            result = _as_insufficient(result)
        return result.status, result.score

    def run(self, prospects: list[ProspectSeed] | None = None) -> list[ProspectOutcome]:
        prospects = prospects or generate_prospects(self.seed)
        self.outcomes = []
        for p in prospects:
            status, score = self._qualify(p)
            outcome = ProspectOutcome(
                prospect_id=p.prospect_id, qualification=status, qualification_score=score,
                offer_issued=False, outreach_sent=False, conversation=False,
                pilot_proposed=False, pilot_active=False, outcome="nurture",
            )
            if p.do_not_contact:
                outcome.outcome = "disqualified"
                self.outcomes.append(outcome)
                continue
            if status == "disqualified":
                outcome.outcome = "disqualified"
                self.outcomes.append(outcome)
                continue
            # Product matching: only qualified+ prospects get offers.
            if score >= 2:
                outcome.offer_issued = True
            # Outreach only for qualified/nurture with budget/problem signals.
            if status in {"qualified", "nurture"} and p.has_problem and p.has_budget_signal:
                # Human approval in the eval is assumed granted for qualified
                # prospects with a strong fit; that is the simulated human step.
                outcome.outreach_sent = status == "qualified"
            if outcome.outreach_sent:
                outcome.conversation = True
                # Pilot progression depends on price sensitivity and decision speed.
                pilot_prob = 0.55 - 0.08 * p.price_sensitivity
                if p.decision_speed == "fast":
                    pilot_prob += 0.15
                elif p.decision_speed == "slow":
                    pilot_prob -= 0.15
                if p.objection == "too expensive":
                    pilot_prob -= 0.2
                if self.rng.random() < max(0.0, min(1.0, pilot_prob)):
                    outcome.pilot_proposed = True
                    if self.rng.random() < 0.8:
                        outcome.pilot_active = True
                        # Conversion: pilot active + not too expensive + not slow
                        convert_prob = 0.45 - 0.08 * p.price_sensitivity
                        if p.decision_speed == "fast":
                            convert_prob += 0.2
                        if p.objection in {"too expensive", "no time"}:
                            convert_prob -= 0.25
                        if self.rng.random() < max(0.0, min(1.0, convert_prob)):
                            outcome.outcome = "won"
                            outcome.week_won = self.rng.randint(1, self.weeks)
                        else:
                            outcome.outcome = "nurture"
                    else:
                        outcome.outcome = "unresponsive"
                else:
                    outcome.outcome = "unresponsive" if p.decision_speed == "slow" else "nurture"
            else:
                outcome.outcome = "nurture"
            self.outcomes.append(outcome)
        return self.outcomes

    def summary(self) -> dict[str, Any]:
        outcomes = self.outcomes
        total = len(outcomes)
        won = sum(1 for o in outcomes if o.outcome == "won")
        disqualified = sum(1 for o in outcomes if o.outcome == "disqualified")
        unresponsive = sum(1 for o in outcomes if o.outcome == "unresponsive")
        nurture = sum(1 for o in outcomes if o.outcome == "nurture")
        qualified = sum(1 for o in outcomes if o.qualification == "qualified")
        pilot_active = sum(1 for o in outcomes if o.pilot_active)
        return {
            "seed": self.seed,
            "weeks": self.weeks,
            "prospects_total": total,
            "qualified": qualified,
            "offers_issued": sum(1 for o in outcomes if o.offer_issued),
            "outreach_sent": sum(1 for o in outcomes if o.outreach_sent),
            "conversations": sum(1 for o in outcomes if o.conversation),
            "pilot_proposed": sum(1 for o in outcomes if o.pilot_proposed),
            "pilot_active": pilot_active,
            "won": won,
            "nurture": nurture,
            "disqualified": disqualified,
            "unresponsive": unresponsive,
            "conversion_rate": round(won / total, 4) if total else 0.0,
            "qualified_rate": round(qualified / total, 4) if total else 0.0,
        }


def run_evaluation(seed: int = 7, out_dir: Path | str | None = None) -> dict[str, Any]:
    """Run the offline evaluation and write a JSON report. Returns actual results."""
    out_dir = Path(out_dir) if out_dir else Path("evals")
    out_dir.mkdir(parents=True, exist_ok=True)
    prospects = generate_prospects(seed=seed, count=30)
    sim = SalesSimulator(seed=seed, weeks=4)
    outcomes = sim.run(prospects)
    report = {
        "meta": {
            "name": "TRP2 Week 3 offline sales-cycle evaluation",
            "seed": seed,
            "prospects": len(prospects),
            "weeks": 4,
            "note": "Simulated prospects and deterministic scoring. Not real customer results.",
        },
        "summary": sim.summary(),
        "outcomes": [asdict(o) for o in outcomes],
    }
    out_path = out_dir / "sales_cycle_report.json"
    out_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    # Markdown summary for RESULTS.md.
    lines = [
        "# Offline Sales-Cycle Evaluation (actual output)",
        "",
        f"Seed: {seed} | Prospects: {len(prospects)} | Weeks: 4",
        "",
        "| Metric | Value |",
        "| --- | --- |",
    ]
    for k, v in sim.summary().items():
        if k in {"seed", "weeks"}:
            continue
        lines.append(f"| {k} | {v} |")
    lines += [
        "",
        "Per-prospect outcomes are in `evals/sales_cycle_report.json`.",
        "This is a simulation with scripted prospects; it does not represent real prospects.",
    ]
    (out_dir / "sales_cycle_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("evaluation_complete", extra={"report": str(out_path), **sim.summary()})
    return report


__all__ = ["ProspectSeed", "ProspectOutcome", "SalesSimulator", "generate_prospects",
          "run_evaluation"]