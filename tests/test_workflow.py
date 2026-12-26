from __future__ import annotations

import pytest

from sales_operator.workflow import run_sales_workflow


class FakeOperator:
    def __init__(self, fail_on: str | None = None):
        self.calls = []
        self.fail_on = fail_on

    def orchestrate(self, *, agent_id, payload, idempotency_key, scope):
        self.calls.append(
            {
                "agent_id": agent_id,
                "payload": payload,
                "idempotency_key": idempotency_key,
                "scope": scope,
            }
        )
        if agent_id == self.fail_on:
            raise RuntimeError(f"{agent_id} failed")
        return {"agent_id": agent_id, "status": "ok", "output": {"review_required": True}}


def test_workflow_runs_research_then_strategy_with_scoped_idempotency():
    operator = FakeOperator()

    result = run_sales_workflow(
        operator,
        workflow_id="wf-test-001",
        prospect_id="P-0",
        product_id="prod_action_guard",
    )

    assert [call["agent_id"] for call in operator.calls] == [
        "research_agent",
        "sales_strategy_agent",
    ]
    assert operator.calls[0]["idempotency_key"] == "wf-test-001:research"
    assert operator.calls[0]["scope"] == "langgraph:research"
    assert operator.calls[0]["payload"] == {"prospect_id": "P-0"}
    assert operator.calls[1]["idempotency_key"] == "wf-test-001:strategy"
    assert operator.calls[1]["scope"] == "langgraph:strategy"
    assert operator.calls[1]["payload"] == {"product_id": "prod_action_guard"}
    assert result["research"]["status"] == "ok"
    assert result["strategy"]["status"] == "ok"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("workflow_id", ""),
        ("prospect_id", ""),
        ("product_id", ""),
    ],
)
def test_workflow_rejects_blank_required_inputs(field, value):
    operator = FakeOperator()
    inputs = {
        "workflow_id": "wf-test-002",
        "prospect_id": "P-0",
        "product_id": "prod_action_guard",
    }
    inputs[field] = value

    with pytest.raises(ValueError):
        run_sales_workflow(operator, **inputs)

    assert operator.calls == []


def test_strategy_does_not_run_when_research_fails():
    operator = FakeOperator(fail_on="research_agent")

    with pytest.raises(RuntimeError, match="research_agent failed"):
        run_sales_workflow(
            operator,
            workflow_id="wf-test-003",
            prospect_id="P-0",
            product_id="prod_action_guard",
        )

    assert [call["agent_id"] for call in operator.calls] == ["research_agent"]
