"""Tests: kill switch, opt-outs, idempotency, retries, authorization."""

from __future__ import annotations

import pytest

from sales_operator.safety.authorization import AuthorizationService, Principal
from sales_operator.safety.guards import KillSwitch, OptOutRegistry
from sales_operator.safety.idempotency import IdempotencyStore, RetryPolicy, run_idempotent
from sales_operator.utils.errors import (
    ApprovalRequired,
    KillSwitchActive,
    OptOutBlocked,
    PermissionDenied,
)


def test_kill_switch_blocks(operator):
    operator.kill_switch.activate(actor="own_ceo", reason="test")
    try:
        with pytest.raises(KillSwitchActive):
            operator.kill_switch.assert_clear("test_action")
        assert operator.kill_switch.get_state().active is True
    finally:
        operator.kill_switch.deactivate(actor="own_ceo", reason="done")
    assert operator.kill_switch.get_state().active is False


def test_kill_switch_persists_across_instances(db, settings):
    ks1 = KillSwitch(db, settings.kill_switch_file)
    ks1.activate(actor="own_ceo", reason="persist")
    ks2 = KillSwitch(db, settings.kill_switch_file)
    assert ks2.get_state().active is True
    ks2.deactivate(actor="own_ceo", reason="clear")
    assert ks2.get_state().active is False


def test_opt_out_registry(db):
    db.execute_write(
        "INSERT INTO prospects (prospect_id, full_name, status) VALUES ('O1','X','new')"
    )
    reg = OptOutRegistry(db)
    reg.assert_contactable("O1", "email")
    reg.record_opt_out(prospect_id="O1", channel="email", reason="stop", actor="own_ceo")
    with pytest.raises(OptOutBlocked):
        reg.assert_contactable("O1", "email")


def test_opt_out_suppress_email(db):
    db.execute_write(
        "INSERT INTO prospects (prospect_id, full_name, status, email) "
        "VALUES ('O2','Y','new','stop@example.com')"
    )
    reg = OptOutRegistry(db)
    reg.suppress_email("STOP@example.com")
    assert reg.is_opted_out("O2")


def test_idempotency_same_key_different_payload(db):
    store = IdempotencyStore(db)
    store.begin("k", "s", {"a": 1})
    with pytest.raises(Exception):
        store.begin("k", "s", {"a": 2})


def test_idempotency_replay(db):
    store = IdempotencyStore(db)
    calls = []

    def op():
        calls.append(1)
        return "ok"

    r1 = run_idempotent(store, key="k2", scope="s", payload={"x": 1}, operation=op)
    r2 = run_idempotent(store, key="k2", scope="s", payload={"x": 1}, operation=op)
    assert r1 == r2 == "ok"
    assert len(calls) == 1


def test_retry_policy_exhausts(db):
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise ConnectionError("transient")
        return "done"

    policy = RetryPolicy(max_attempts=5, base_delay=0.01)
    assert policy.run(flaky, label="test") == "done"
    assert len(attempts) == 3


def test_retry_policy_gives_up():
    attempts = []

    def always_fails():
        attempts.append(1)
        raise ValueError("permanent")

    policy = RetryPolicy(max_attempts=2, base_delay=0.01)
    with pytest.raises(Exception):
        policy.run(always_fails, label="test")
    assert len(attempts) == 2


def test_agent_cannot_self_approve(operator):
    agent = Principal("outreach_agent", "agent", frozenset({"outreach:send"}))
    with pytest.raises(PermissionDenied):
        operator.auth.assert_consequential_allowed(
            principal=agent, action="outreach_send", approver=agent,
            autonomy_level="supervised",
        )


def test_requires_human_approval(operator):
    agent = Principal("outreach_agent", "agent", frozenset({"outreach:send"}))
    with pytest.raises(ApprovalRequired):
        operator.auth.assert_consequential_allowed(
            principal=agent, action="outreach_send", approver=None,
            autonomy_level="supervised",
        )


def test_permission_denied_for_unknown_action(operator):
    agent = Principal("research_agent", "agent", frozenset({"prospects:read"}))
    with pytest.raises(PermissionDenied):
        operator.auth.require(agent, "pilots:start")