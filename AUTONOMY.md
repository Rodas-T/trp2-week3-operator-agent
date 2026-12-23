# Autonomy — TRP2 Week 3 Operator Agent

## What the system can do autonomously (within permissions, kill switch clear)
- Read/query prospects, organizations, products, conversations, audit events.
- Research a prospect and score qualification from supplied facts only.
- Prepare an evidence-based offer draft (no send).
- Draft an outreach message / follow-up (no send).
- Propose a pilot with success criteria (no approve/start).
- Update pipeline stage and next action.
- Record agent decisions and audit events.
- Run the offline sales-cycle evaluation and smoke test.

## What requires human approval (a distinct owner, never the agent)
- Send any outbound message (email/call/meeting).
- Approve or start a pilot.
- Commit spend or a contract.
- Export data or use credentials.
- Delete a prospect or override an opt-out.
- Deactivate the kill switch.

## What is never done autonomously
- No agent approves its own consequential action.
- No spend/contract commitment by an agent.
- No unverified product claim presented as fact.
- No contact with opted-out / do-not-contact prospects.
- No Sim Hours connection or API use (blocked by design).

## Autonomy limits
- Max actions per agent run (per spec): research 15, strategy 10, outreach 12,
  pilot 10, account 10.
- Max auto follow-ups per day: 10 (configurable).
- Max auto pilots per month: 3 (configurable).
- Max outreach per day: 25 (configurable).
- Bounded retries (default 3 attempts, exponential backoff up to 8s).
- Autonomy level default: supervised.

## Failure handling
- Kill switch active -> action blocked, audit recorded, KillSwitchActive raised.
- Approval pending/rejected/expired -> ApprovalPending/ApprovalDenied/ValidationError.
- Opt-out -> OptOutBlocked before any send.
- Idempotency conflict -> IdempotencyConflict raised.
- Retry exhausted -> RetryExhausted with clear failure state + audit + failures table.
- Ambiguous/unsupported request -> AmbiguousRequest/UnsupportedRequest raised; no guessing.