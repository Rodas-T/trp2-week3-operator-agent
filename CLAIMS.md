# Claims — TRP2 Week 3 Operator Agent

This document distinguishes verified capabilities, prototypes, assumptions, and
untested features. Nothing here overstates the system.

## Verified (evidenced by tests/smoke/eval)
- SQLite persistence with idempotent migrations and recovery (integrity check).
- Append-only, tamper-evident-structured audit logging (verify_chain tested).
- Kill switch (file + DB flag, OR semantics) blocks autonomous actions; tested.
- Opt-out / do-not-contact enforcement before outreach; tested.
- Idempotency keys prevent duplicate actions after retries/restarts; tested.
- No agent self-approval of consequential actions; tested.
- Human approval required for consequential actions; tested (pending/rejected/approved).
- Bounded retries with clear failure states; tested.
- Five distinct agents with explicit responsibilities and denied permissions; tested.
- Offline sales-cycle evaluation runs and produces actual, non-manufactured output.
- Offline smoke test passes (10 checks).
- Interim Sim Hours world spec validates (4 groups, 15 components, 5 people,
  8 connections, 3 failure scenarios).

## Prototype (not production-certified)
- Action Guard product (prod_action_guard): claim_status = prototype.
- Sim Hours integration adapter: stub; never connects, never invents contracts.

## Untested (must not be represented as verified)
- Week 2 Delivery Harness (prod_week2_harness): claim_status = untested.
  It has NOT passed its final assessment. No measured baseline for decision time
  or accuracy. Does not guarantee correct AI outputs.

## Assumptions (documented, not proven)
- The sales-cycle evaluation uses 30 simulated, seeded prospects; results are
  simulated, not real customer outcomes.
- Human approval in the eval is simulated as "granted for qualified prospects";
  no live human has exercised the approval loop end-to-end.
- Week-based memory (memory/) is implemented and wired but not exercised
  end-to-end in the evaluation.
- Restart recovery is covered by idempotency keys + migrations but not crash-injection tested.

## Not claimed
- No real Sim Hours endpoints, methods, or credentials.
- No real customer records or test results.
- No paid APIs, subscriptions, or services.
- No binding product pricing.
- No claim that the Week 2 harness passed its final assessment.