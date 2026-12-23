"""Agent and owner registries persisted in SQLite and mirrored to registries/ JSON."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from sales_operator.agents.registry import AGENT_IDS, all_agent_specs
from sales_operator.database.connection import Database
from sales_operator.utils.logging import get_logger

log = get_logger("operator.registry")


def seed_owners(db: Database, owners: list[dict[str, Any]] | None = None) -> None:
    """Seed owners. Defaults are fictional placeholders only; no real identities."""
    rows = owners or [
        {"owner_id": "own_ceo", "full_name": "Owner (CEO placeholder)", "role": "CEO",
         "is_authorized_approver": 1},
        {"owner_id": "own_fd", "full_name": "Owner (Finance placeholder)", "role": "Finance Director",
         "is_authorized_approver": 1},
        {"owner_id": "own_dm", "full_name": "Owner (Delivery placeholder)", "role": "Delivery Manager",
         "is_authorized_approver": 0},
    ]
    for o in rows:
        db.execute_write(
            """
            INSERT INTO owners (owner_id, full_name, email, role, is_authorized_approver, is_active)
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT(owner_id) DO UPDATE SET
                full_name = excluded.full_name,
                role = excluded.role,
                is_authorized_approver = excluded.is_authorized_approver
            """,
            (o["owner_id"], o.get("full_name", ""), o.get("email"),
             o.get("role", ""), int(o.get("is_authorized_approver", 0))),
        )


def seed_products(db: Database, products: list[dict[str, Any]]) -> None:
    """Seed product records with explicit claim statuses."""
    for p in products:
        db.execute_write(
            """
            INSERT INTO products
                (product_id, name, summary, claim_status, capabilities_json,
                 limitations_json, evidence_json, pricing_note, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT(product_id) DO UPDATE SET
                name = excluded.name,
                summary = excluded.summary,
                claim_status = excluded.claim_status,
                capabilities_json = excluded.capabilities_json,
                limitations_json = excluded.limitations_json,
                evidence_json = excluded.evidence_json,
                pricing_note = excluded.pricing_note,
                is_active = 1
            """,
            (
                p["product_id"], p["name"], p["summary"], p["claim_status"],
                json.dumps(p.get("capabilities", [])),
                json.dumps(p.get("limitations", [])),
                json.dumps(p.get("evidence", [])),
                p.get("pricing_note"),
            ),
        )


def export_registries(db: Database, out_dir: Path) -> dict[str, int]:
    """Write agent and owner registries to registries/*.json for human review."""
    out_dir.mkdir(parents=True, exist_ok=True)
    agents = [asdict(s) for s in all_agent_specs()]
    (out_dir / "agents.json").write_text(
        json.dumps(agents, indent=2, default=str), encoding="utf-8"
    )
    owner_rows = db.query("SELECT * FROM owners ORDER BY owner_id")
    (out_dir / "owners.json").write_text(
        json.dumps([dict(r) for r in owner_rows], indent=2, default=str), encoding="utf-8"
    )
    product_rows = db.query("SELECT * FROM products ORDER BY product_id")
    serialized = []
    for r in product_rows:
        d = dict(r)
        for k in ("capabilities_json", "limitations_json", "evidence_json"):
            try:
                d[k] = json.loads(d[k])
            except json.JSONDecodeError:
                pass
        serialized.append(d)
    (out_dir / "products.json").write_text(
        json.dumps(serialized, indent=2, default=str), encoding="utf-8"
    )
    return {"agents": len(agents), "owners": len(owner_rows), "products": len(serialized)}


__all__ = ["seed_owners", "seed_products", "export_registries", "AGENT_IDS"]