"""Offline smoke test: no network, no credentials required.

Verifies: DB init/migration, audit logging, kill switch activation blocks actions,
opt-out enforcement, idempotency duplicate prevention, authorization (no
agent self-approval), product claim statuses, and the sales evaluation smoke run.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from sales_operator.agents.registry import all_agent_specs
from sales_operator.audit.log import verify_chain
from sales_operator.config import Settings
from sales_operator.database import init_database
from sales_operator.operator import Operator
from sales_operator.products.catalog import PRODUCTS, seed_products
from sales_operator.research.qualification import qualify
from sales_operator.safety.authorization import AuthorizationService, Principal
from sales_operator.safety.guards import KillSwitch, OptOutRegistry
from sales_operator.utils.errors import ApprovalRequired, KillSwitchActive, OptOutBlocked, PermissionDenied


def run_smoke(settings: Settings | None = None) -> bool:
    settings = settings or Settings()
    settings.ensure_dirs()
    tmpdir = Path(tempfile.mkdtemp(prefix="operator_smoke_"))
    test_settings = Settings(
        workspace=tmpdir,
        database_path=tmpdir / "operator.db",
        memory_dir=tmpdir / "memory",
        traces_dir=tmpdir / "traces",
        eval_dir=tmpdir / "evals",
        kill_switch_file=tmpdir / "KILL_SWITCH",
    )
    db = init_database(test_settings)
    seed_products(db)
    operator = Operator(test_settings, db=db)
    checks: list[dict[str, Any]] = []

    def check(name: str, fn) -> None:
        try:
            fn()
            checks.append({"name": name, "status": "pass"})
        except Exception as exc:  # noqa: BLE001 - smoke reports all failures
            checks.append({"name": name, "status": "fail", "error": str(exc)})

    # 1. Schema/integrity
    def _integrity() -> None:
        row = db.query_one("PRAGMA integrity_check")
        val = dict(row).get("integrity_check") or list(row)[0]
        assert row and val == "ok"

    check("database_integrity", _integrity)

    # 2. Audit chain
    def _audit() -> None:
        assert verify_chain(db)

    check("audit_chain", _audit)

    # 3. Products carry honest claim statuses
    def _products() -> None:
        rows = db.query("SELECT product_id, claim_status FROM products ORDER BY product_id")
        statuses = {r["product_id"]: r["claim_status"] for r in rows}
        assert statuses.get("prod_week2_harness") == "untested"
        assert statuses.get("prod_action_guard") == "prototype"

    check("product_claim_statuses", _products)

    # 4. Kill switch blocks autonomous action
    def _kill() -> None:
        operator.kill_switch.activate(actor="test", reason="smoke")
        try:
            operator.kill_switch.assert_clear("smoke")
            raise AssertionError("kill switch did not block")
        except KillSwitchActive:
            pass
        finally:
            operator.kill_switch.deactivate(actor="test", reason="smoke done")

    check("kill_switch_blocks", _kill)

    # 5. Opt-out blocks outreach
    def _optout() -> None:
        db.execute_write(
            "INSERT INTO prospects (prospect_id, full_name, status, do_not_contact) "
            "VALUES ('OPT-1', 'Opt Out Test', 'new', 1)"
        )
        reg = OptOutRegistry(db)
        try:
            reg.assert_contactable("OPT-1", "email")
            raise AssertionError("opt-out did not block")
        except OptOutBlocked:
            pass

    check("opt_out_blocks", _optout)

    # 6. Idempotency prevents duplicate send
    def _idempotency() -> None:
        db.execute_write(
            "INSERT INTO prospects (prospect_id, full_name, status) VALUES ('IDEM-1', 'Idem Test', 'new')"
        )
        from sales_operator.safety.idempotency import IdempotencyStore, run_idempotent

        store = IdempotencyStore(db)
        calls = {"n": 0}

        def _op() -> str:
            calls["n"] += 1
            return "sent"

        r1 = run_idempotent(store, key="k1", scope="test", payload={"a": 1}, operation=_op)
        r2 = run_idempotent(store, key="k1", scope="test", payload={"a": 1}, operation=_op)
        assert r1 == r2 == "sent"
        assert calls["n"] == 1, f"expected 1 execution, got {calls['n']}"

    check("idempotency_prevents_duplicate", _idempotency)

    # 7. Agent cannot approve own action
    def _no_self_approval() -> None:
        auth = AuthorizationService(db)
        agent = Principal("outreach_agent", "agent", frozenset({"outreach:send"}))
        approver = Principal("outreach_agent", "agent", frozenset({"outreach:send"}))
        try:
            auth.assert_consequential_allowed(
                principal=agent, action="outreach_send", approver=approver,
                autonomy_level="supervised",
            )
            raise AssertionError("agent self-approval allowed")
        except PermissionDenied:
            pass

    check("agent_cannot_self_approve", _no_self_approval)

    # 8. Qualification honors opt-out
    def _qual() -> None:
        result = qualify(
            {"prospect_id": "Q1", "do_not_contact": True},
            {"has_organization": True, "has_contact": True, "has_problem": True,
             "has_budget_signal": True, "has_timeline": True},
        )
        assert result.status == "disqualified"

    check("qualification_respects_opt_out", _qual)

    # 9. Evaluation smoke runs and reports 30 prospects
    def _eval() -> None:
        from sales_operator.evals.sales_cycle import run_evaluation

        report = run_evaluation(seed=1, out_dir=tmpdir / "evals")
        assert report["meta"]["prospects"] == 30
        assert "summary" in report

    check("evaluation_smoke", _eval)

    # 10. Registry has five distinct agents
    def _agents() -> None:
        specs = all_agent_specs()
        assert len(specs) == 5
        ids = {s.agent_id for s in specs}
        assert len(ids) == 5

    check("five_distinct_agents", _agents)

    print(json.dumps({"smoke": "PASS" if all(c["status"] == "pass" for c in checks) else "FAIL",
                     "checks": checks}, indent=2, default=str))
    return all(c["status"] == "pass" for c in checks)


__all__ = ["run_smoke"]