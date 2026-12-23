# Failures — TRP2 Week 3 Operator Agent

## Verified (tests pass)
All 21 pytest tests pass; smoke test passes (10 checks); sales-cycle evaluation runs
and produces actual output (evals/sales_cycle_report.json). See RESULTS.md.

## Incomplete (implemented but not end-to-end verified with humans)
- End-to-end human approval loop for outreach/pilot (approvals are gated in code and
  testable via decide_approval, but no live human has exercised it).
- Week-based memory persisted to memory/ is wired in code but not yet exercised end-to-end
  in the evaluation (memory_index table exists; WeekMemory class implemented).
- Restart recovery after a mid-action crash is covered by idempotency keys + migration
  logic, but not exercised with a real crash injection test.

## Blocked
1. **Actual Sim Hours world creation and validation.** No Sim Hours credentials, API
   documentation, or network access are available. The local interim world specification
   (worlds/interim/sim_hours_world.json) and validator (world_validator.py) are implemented
   and pass. The Sim Hours adapter (src/sales_operator/integrations/sim_hours.py) never
   connects and never invents API contracts. Unblocked only when credentials, documented
   interfaces, and explicit owner enablement (OPERATOR_SIM_HOURS_ENABLED=1) are provided.
2. **Paid models / external providers.** OPERATOR_ALLOW_PAID_MODELS is False by default;
   the mock provider is used. No paid APIs/subscriptions/services introduced.
3. **Real customer records / test results.** None invented; all prospects in the eval are
   simulated and clearly labeled.

## Known gaps (documented, not hidden)
- No formal language (Lean 4) formalization of business rules (Week 2 stretch target only;
  not required for Week 3 operator).
- No production deployment or independent audit of Action Guard prototype.
- No measured baseline for decision time/accuracy (inherited from Week 2 unverified product).