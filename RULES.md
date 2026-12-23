# Rules — TRP2 Week 3 Operator Agent

Safety and autonomy rules. These are enforced in code where possible and documented
here for human review.

## Autonomy levels
- ``supervised`` (default): agents act only within explicit permissions; every
  consequential external action requires human approval.
- ``assist``: agent proposes; human executes.
- ``full``: owner may act for non-critical actions; critical actions still need a
  distinct approver. Agents never self-approve.

Set with ``OPERATOR_AUTONOMY``. ``full`` is not a license to bypass approvals.

## Actions requiring human approval (always)
outreach_send, email_send, call_schedule, pilot_approve, pilot_start,
contract_commit, spend_commit, data_export, credential_use, prospect_delete,
opt_out_override, kill_switch_deactivate.

## No self-approval
An agent cannot approve its own consequential action. An owner cannot approve
their own pilot_approve/pilot_start (use a second owner). Terminal/session access
is NOT owner identity.

## Kill switch
A file (``KILL_SWITCH``) plus a DB flag (OR semantics). When active, all
autonomous outbound/consequential actions are blocked. Read-only queries and
owner-initiated deactivation still work. Activated/deactivated only by an owner.

## Opt-out / do-not-contact
Enforced at prospect level (``do_not_contact`` flag, opted-out timestamp, status).
Checked immediately before any outreach/follow-up send. Email suppression by
address supported. Opt-outs are audited.

## Idempotency
Every side-effecting action carries an idempotency key scoped to a namespace,
bound to a request-hash. Replay with the same key+payload returns the original
response and never re-executes. Different payload under the same key is rejected.
Crash-recovery (``in_progress``) keys are treated as retryable, not duplicates.

## Retries
Bounded (default 3 attempts, exponential backoff up to 8s). Non-retryable errors
fail fast. Exhausted retries produce a clear failure state and an audit event.

## Least privilege
Five agents only, each with explicit responsibilities and denied permissions.
Unknown actions are denied by default (fail closed). Agents may not hold their
own denied permissions.

## Audit
Append-only audit events (never updated/deleted via public API). Each event
records actor, action, entity, outcome, and redacted detail. Secrets and direct
identifiers are redacted. Audit chain verified in tests.

## Data
All records fictional. No real customer data, credentials, or API keys. Secrets
come from environment variables only and are never logged or written to the DB.