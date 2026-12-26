"""LangGraph workflow for supervised prospect research and offer preparation."""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph


class SalesWorkflowState(TypedDict, total=False):
    operator: Any
    workflow_id: str
    prospect_id: str
    product_id: str
    research: dict[str, Any]
    strategy: dict[str, Any]


def _run_research(state: SalesWorkflowState) -> dict[str, Any]:
    operator = state["operator"]
    workflow_id = state["workflow_id"]
    result = operator.orchestrate(
        agent_id="research_agent",
        payload={"prospect_id": state["prospect_id"]},
        idempotency_key=f"{workflow_id}:research",
        scope="langgraph:research",
    )
    return {"research": result}


def _run_strategy(state: SalesWorkflowState) -> dict[str, Any]:
    operator = state["operator"]
    workflow_id = state["workflow_id"]
    result = operator.orchestrate(
        agent_id="sales_strategy_agent",
        payload={"product_id": state["product_id"]},
        idempotency_key=f"{workflow_id}:strategy",
        scope="langgraph:strategy",
    )
    return {"strategy": result}


def build_sales_workflow():
    """Build the graph; the existing Operator is supplied at invocation time."""
    graph = StateGraph(SalesWorkflowState)
    graph.add_node("research", _run_research)
    graph.add_node("strategy", _run_strategy)
    graph.add_edge(START, "research")
    graph.add_edge("research", "strategy")
    graph.add_edge("strategy", END)
    return graph.compile()


def run_sales_workflow(
    operator: Any,
    *,
    workflow_id: str,
    prospect_id: str,
    product_id: str,
) -> dict[str, Any]:
    """Run research followed by offer preparation; no external action is sent."""
    if not workflow_id.strip():
        raise ValueError("workflow_id must not be empty")
    if not prospect_id.strip():
        raise ValueError("prospect_id must not be empty")
    if not product_id.strip():
        raise ValueError("product_id must not be empty")

    graph = build_sales_workflow()
    return graph.invoke(
        {
            "operator": operator,
            "workflow_id": workflow_id,
            "prospect_id": prospect_id,
            "product_id": product_id,
        }
    )
