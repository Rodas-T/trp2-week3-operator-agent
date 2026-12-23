# Results — TRP2 Week 3 Operator Agent

Actual, measured output. Nothing here is manufactured.

## Test suite
Framework: pytest. Command: `$env:PYTHONPATH="src"; python -m pytest -q`
Result: **21 passed, 0 failed** (21 collected) (tests/test_foundation.py, tests/test_operator.py,
tests/test_safety.py).

Coverage areas: database migrations & recovery & integrity & transaction rollback;
audit append-only & chain validity; kill switch (activation blocks, persists across
instances, deactivates); opt-out registry & email suppression; idempotency (same-key
replay, different-payload rejection); retry policy (exhaustion & give-up); authorization
(no agent self-approval, human approval required, unknown-action denied); approval flow
(pending/rejected/approved, execution, audit); task orchestration & audit recording;
kill switch blocks tasks.

## Smoke test
Command: `$env:PYTHONPATH="src"; python -m sales_operator.cli smoke`
Result: **PASS**. 10 checks: database_integrity, audit_chain, product_claim_statuses,
kill_switch_blocks, opt_out_blocks, idempotency_prevents_duplicate,
agent_cannot_self_approve, qualification_respects_opt_out, evaluation_smoke,
five_distinct_agents.

## Sales-cycle evaluation (actual output)
Command: `$env:PYTHONPATH="src"; python -m sales_operator.cli eval --seed 7`
Report: evals/sales_cycle_report.json (30 simulated prospects, seeded deterministic,
4-week cycle, offline, mock model).

Summary (seed 7):
- prospects_total: 30
- qualified: 9 (qualified_rate 0.30)
- offers_issued: 28
- outreach_sent: 9
- conversations: 9
- pilot_proposed: 2
- pilot_active: 2
- won: 2 (conversion_rate 0.0667)
- nurture: 22
- disqualified: 2
- unresponsive: 4

Notes: simulated prospects and deterministic scoring; not real customer results. The
evaluation does not fabricate outcomes — numbers are computed from the simulated run.
Opted-out prospects (2) are disqualified and never contacted.

## World validator
Command: `$env:PYTHONPATH="src"; python -m sales_operator.integrations.world_validator worlds/interim/sim_hours_world.json`
Result: **WORLD SPEC VALID** — 4 groups, 5 people, 15 components, 8 connections,
3 failure scenarios.

## Sim Hours
Actual Sim Hours world creation/validation: BLOCKED (no credentials, API docs, or network).
See FAILURES.md.