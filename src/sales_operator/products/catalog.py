"""Product records and evidence-based offers.

Both products are marked with honest claim_status. The Week 2 delivery harness is
UNVERIFIED (it has not passed its final assessment). Action Guard is a prototype.
No claim of proven results is made.
"""

from __future__ import annotations

from typing import Any

# Fictional product catalog. Evidence is explicit; anything not evidenced is
# marked as prototype/assumption/untested.
PRODUCTS: list[dict[str, Any]] = [
    {
        "product_id": "prod_week2_harness",
        "name": "Week 2 Delivery Harness (unverified)",
        "summary": (
            "The Week 2 delivery harness: a documentation/constitution-and-validation "
            "approach for turning ambiguous client context into testable AI-readable rules."
        ),
        "claim_status": "untested",  # unverified product; must not be claimed as passed
        "capabilities": [
            "Structured constitution authoring with rule IDs and sources",
            "Two-pass validation (baseline vs constitution) with recorded results",
            "Evidence-based improvement and retest workflow",
        ],
        "limitations": [
            "Has not passed its final assessment; unverified",
            "No measured baseline for decision time or accuracy",
            "Does not itself guarantee correct AI outputs",
        ],
        "evidence": [
            "Week 2 assignment brief (fictional NorthBridge scenario)",
            "Constitution V1/V2 and validation log produced in Week 2",
        ],
        "pricing_note": "Quote only after scope confirmation by a human; no binding price.",
    },
    {
        "product_id": "prod_action_guard",
        "name": "Action Guard prototype",
        "summary": (
            "A prototype for controlled, auditable AI actions: least privilege, "
            "approval gates, idempotency, kill switch, and full audit."
        ),
        "claim_status": "prototype",
        "capabilities": [
            "Human approval before external outreach or consequential actions",
            "Global kill switch and opt-out/do-not-contact enforcement",
            "Idempotent retries with duplicate prevention",
            "Append-only audit logging and bounded retries",
        ],
        "limitations": [
            "Prototype; not production-certified",
            "Offline/mock model only; no external integrations enabled by default",
            "Requires human owner setup and authorization",
        ],
        "evidence": [
            "This repository's safety design and automated tests",
            "No independent audit or production deployment yet",
        ],
        "pricing_note": "Prototype evaluation; pricing after scope confirmation by a human.",
    },
]


def get_products(db: Database) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM products WHERE is_active = 1 ORDER BY product_id")
    out = []
    for r in rows:
        d = dict(r)
        for k in ("capabilities_json", "limitations_json", "evidence_json"):
            try:
                d[k.replace("_json", "_list")] = json.loads(d[k])
            except json.JSONDecodeError:
                d[k.replace("_json", "_list")] = []
        out.append(d)
    return out


def seed_products(db: Database) -> None:
    from sales_operator.agents.persist import seed_products as _seed

    _seed(db, PRODUCTS)


def build_offer(
    db: Database,
    *,
    offer_id: str,
    product_id: str,
    prospect_id: str | None,
    title: str,
    rationale: str,
    price_cad: int | None = None,
    validity_days: int = 30,
) -> str:
    import json

    db.execute_write(
        """
        INSERT INTO offers (offer_id, product_id, prospect_id, title, rationale,
                           price_cad, validity_days, requires_approval)
        VALUES (?, ?, ?, ?, ?, ?, ?, 1)
        ON CONFLICT(offer_id) DO NOTHING
        """,
        (offer_id, product_id, prospect_id, title, rationale, price_cad, validity_days),
    )
    return offer_id


__all__ = ["PRODUCTS", "get_products", "seed_products", "build_offer"]