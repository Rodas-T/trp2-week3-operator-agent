"""Agent module entry points, so stages can call agent functions directly."""

from sales_operator.agents.registry import AGENT_IDS, AGENT_SPECS, get_agent_spec, all_agent_specs
from sales_operator.agents.runtime import (
    AgentResult,
    AgentContext,
    run_agent,
    run_research,
    run_sales_strategy,
    run_outreach,
    run_pilot,
    run_account,
)

__all__ = [
    "AGENT_IDS",
    "AGENT_SPECS",
    "get_agent_spec",
    "all_agent_specs",
    "AgentResult",
    "AgentContext",
    "run_agent",
    "run_research",
    "run_sales_strategy",
    "run_outreach",
    "run_pilot",
    "run_account",
]