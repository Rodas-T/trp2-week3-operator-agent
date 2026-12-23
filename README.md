# TRP2 Week 3 — Operator Agent

A persistent, supervised, multi-agent sales operator built with Python and SQLite.
Offline-first: works with mock responses and no credentials; no paid APIs.

## What this is
A sales operator that can sell two products:
1. **Week 2 Delivery Harness** (`prod_week2_harness`) — UNVERIFIED product; has not passed its final assessment.
2. **Action Guard prototype** (`prod_action_guard`) — controlled, auditable AI actions.

It researches prospects, qualifies opportunities, runs controlled sales conversations,
manages pilots and follow-ups, and persists customer/product/owner/agent context in SQLite,
all under human oversight with safety controls (kill switch, opt-outs, approvals,
idempotency, bounded retries, audit logging).

## Repository layout
```
src/sales_operator/        # Python package (import as sales_operator)
  config.py                # Settings from env; no secrets shipped
  database/                # SQLite connection, migrations, recovery
  audit/                   # Append-only audit logging
  safety/                  # kill switch, opt-outs, idempotency, retries, authorization
  agents/                  # 5 agent specs + runtime + registry persistence
  llm/                     # Mock (offline) model provider
  products/                # Product catalog + offer builder
  research/                # Qualification rubric
  sales/                   # Outreach (approval-gated), pilots, follow-ups
  memory/                  # Week-based customer memory
  evals/                   # 30-prospect, 4-week offline sales-cycle evaluation
  smoke.py                 # Offline smoke test
  cli.py                   # PowerShell-friendly CLI
tests/                     # pytest suite (21 tests, all passing)
evals/                     # Evaluation reports (JSON + MD)
memory/                    # Week-based memory snapshots (JSON)
traces/                    # (reserved) traces
registries/                # Exported agent/owner/product registries (JSON)
worlds/interim/          # Interim Sim Hours world spec + validator
docs/                      # This project's documentation
.w2_reference/             # Read-only Week 2 reference data (NOT modified)
```

## Quick start (PowerShell)
```powershell
# 1. Initialize the database (migrations + recovery report)
$env:PYTHONPATH="src"; python -m sales_operator.cli init

# 2. Run the offline smoke test
$env:PYTHONPATH="src"; python -m sales_operator.cli smoke

# 3. Run the sales-cycle evaluation (30 prospects, 4 weeks)
$env:PYTHONPATH="src"; python -m sales_operator.cli eval --seed 7

# 4. Run the test suite
$env:PYTHONPATH="src"; python -m pytest -q

# 5. Validate the interim Sim Hours world spec
$env:PYTHONPATH="src"; python -m sales_operator.integrations.world_validator worlds/interim/sim_hours_world.json

# 6. Kill switch (human override)
$env:PYTHONPATH="src"; python -m sales_operator.cli kill-switch activate --actor own_ceo --reason "maintenance"
$env:PYTHONPATH="src"; python -m sales_operator.cli kill-switch deactivate --actor own_ceo --reason "done"
```

## Key safety properties (documented in AUTONOMY.md / RULES.md)
- No agent approves its own consequential action.
- External outreach / pilot approval / spend / kill-switch deactivate require a distinct human approver.
- Kill switch (file + DB flag) blocks all autonomous actions; read-only queries still work.
- Opt-out / do-not-contact enforced before any outreach; email suppression supported.
- Idempotency keys prevent duplicate actions after retries/restarts.
- Bounded retries with clear failure states; all failures audited.
- Terminal access is NOT owner identity.

## Products (honest claims)
- Week 2 Delivery Harness: claim_status = **untested** (unverified product).
- Action Guard: claim_status = **prototype**.

See CLAIMS.md and OFFER.md.

## Sim Hours
No Sim Hours credentials, API documentation, or network access are available. The local interim
world specification lives under `worlds/interim/` and is validated by `world_validator.py`.
The Sim Hours adapter (`src/sales_operator/integrations/sim_hours.py`) never connects and never
invents API contracts. Actual Sim Hours world creation/validation is BLOCKED — see FAILURES.md.

## Requirements satisfied
See RESULTS.md (actual test/eval output), FAILURES.md (verified + incomplete + blocked), and
the per-file docs listed in the assignment (OFFER.md, RULES.md, ARCHITECTURE.md, CONTEXT.md,
AUTONOMY.md, CLAIMS.md).

## License / data
All customer, product, and owner records in this project are fictional placeholders. No real
data, credentials, or API keys are stored. See .env.example (placeholders only) and .gitignore.