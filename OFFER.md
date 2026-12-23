# Offer — TRP2 Week 3 Operator Agent

Two products are offered. Claims are honest: each product carries an explicit
``claim_status`` (verified / prototype / assumption / untested). Nothing here
claims the Week 2 harness has passed its final assessment.

## Product 1 — Week 2 Delivery Harness (unverified)
- Product ID: ``prod_week2_harness``
- Claim status: **untested** (unverified product)
- Summary: A documentation/constitution-and-validation approach for turning ambiguous
  client context into testable AI-readable rules, based on the Week 2 NorthBridge
  assignment (fictional Canadian professional services scenario).
- Capabilities (evidence-based):
  - Structured constitution authoring with rule IDs and sources
  - Two-pass validation (baseline vs constitution) with recorded results
  - Evidence-based improvement and retest workflow
- Limitations:
  - Has NOT passed its final assessment; must not be represented as verified
  - No measured baseline for decision time or accuracy
  - Does not itself guarantee correct AI outputs
- Evidence: Week 2 assignment brief; Constitution V1/V2 and validation log produced
  in Week 2 (fictional data only).
- Pricing: Quote only after scope confirmation by a human. No binding price.

## Product 2 — Action Guard prototype
- Product ID: ``prod_action_guard``
- Claim status: **prototype**
- Summary: A prototype for controlled, auditable AI actions: least privilege, approval
  gates, idempotency, kill switch, and full audit.
- Capabilities:
  - Human approval before external outreach or consequential actions
  - Global kill switch and opt-out/do-not-contact enforcement
  - Idempotent retries with duplicate prevention
  - Append-only audit logging and bounded retries
- Limitations:
  - Prototype; not production-certified
  - Offline/mock model only; no external integrations enabled by default
  - Requires human owner setup and authorization
- Evidence: this repository's safety design and automated tests. No independent audit
  or production deployment yet.
- Pricing: Prototype evaluation; pricing after scope confirmation by a human.

## How offers are made
1. Research agent qualifies a prospect from supplied facts only (never invents facts).
2. Sales strategy agent prepares an evidence-based offer draft; it does NOT send.
3. Outreach agent drafts a message; sending requires a distinct human approval.
4. Pilot agent proposes a pilot; approval and start require humans.
5. No agent approves its own consequential action.

## What is NOT offered
- No real customer records, no invented Sim Hours endpoints, no paid APIs,
  no binding pricing, no unverified capability claims.