# Architecture — TRP2 Week 3 Operator Agent

## Overview
Modular Python package ``sales_operator`` backed by SQLite. Single process, offline-first.
One package instance manages one SQLite database; concurrency via SQLite immediate
transactions and WAL mode.

## Layers
1. **config** — ``Settings`` dataclass from environment; no secrets shipped.
2. **database** — connection (WAL, busy_timeout, foreign_keys), migrations (idempotent,
   per-migration transactions), recovery (integrity check + migration application).
3. **audit** — append-only audit events; verify_chain smoke check.
4. **safety** — kill switch, opt-out registry, idempotency store, retry policy,
   authorization service (least privilege, no self-approval).
5. **agents** — five agent specs (research, sales_strategy, outreach, pilot, account)
   with responsibilities/permissions/denied permissions; runtime enforces permissions.
6. **llm** — mock offline chat model (deterministic templates). No real provider by default.
7. **products** — product catalog with honest claim_status; offer builder.
8. **research** — qualification rubric from supplied facts only.
9. **sales** — outreach (approval-gated drafts/sends), pilots (propose/approve/start),
   follow-ups, conversations/messages.
10. **memory** — week-based customer memory (JSON snapshots under memory/).
11. **evals** — 30-prospect, 4-week offline sales-cycle evaluation.
12. **integrations** — Sim Hours adapter (opt-in stub, never connects, never invents
    contracts) and world spec validator.
13. **cli** — init, smoke, eval, status, kill-switch commands.
14. **smoke** — offline smoke test (10 checks).

## Persistence schema
owners, organizations, prospects, contacts, products, offers, conversations, messages,
pipeline, pilots, tasks, followups, approvals, agent_decisions, audit_events,
idempotency_keys, failures, agent_registry, kill_switch, memory_index, schema_migrations.

## Recovery
On every start: open DB, run PRAGMA integrity_check, apply pending migrations.
Corrupt DB raises IntegrityError_. Uncommitted transactions are handled by SQLite
journal; idempotency keys make retries safe after restart.

## Safety enforcement points
- Kill switch asserted before every orchestrated task and external action.
- Opt-out asserted before outreach/follow-up send (re-checked immediately before send).
- Approval required for consequential actions; decided by a distinct owner.
- Idempotency key + request hash gates each side effect.

## PowerShell instructions
```powershell
$env:PYTHONPATH="src"
python -m sales_operator.cli init
python -m sales_operator.cli smoke
python -m sales_operator.cli eval --seed 7
python -m pytest -q
python -m sales_operator.cli kill-switch activate --actor own_ceo --reason "reason"
python -m sales_operator.cli kill-switch deactivate --actor own_ceo --reason "reason"
```