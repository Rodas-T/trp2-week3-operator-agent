# Context — TRP2 Week 3 Operator Agent

## Week 2 product being sold
The Week 2 delivery harness is the fictional NorthBridge Services assignment (Canadian
professional services: implementation, analytics, advisory). It produced a company
constitution (V1/V2) and a validation log across 6 D1 cases + 2 D2 transfer cases,
using a fictional Excel workbook (TRP2_W2_NorthBridge_Data_Revised.xlsx) and a
fictional docx brief. All Week 2 data is fictional; amounts in CAD; exercise date
14 Dec 2026.

The Week 2 harness is an UNVERIFIED product: it has not passed its final assessment.
This operator sells it as such and does not claim it passed.

## Second product
Action Guard prototype — controlled, auditable AI actions (least privilege, approval
gates, idempotency, kill switch, audit). Claim status: prototype.

## Persons / owners (fictional placeholders only)
- own_ceo — Owner (CEO placeholder), authorized approver
- own_fd — Owner (Finance placeholder), authorized approver
- own_dm — Owner (Delivery placeholder), not an approver

No real identities. No real customer records invented.

## Sim Hours context
No Sim Hours credentials, API documentation, or network access available. The interim
world specification is local only (worlds/interim/sim_hours_world.json): 4 groups,
15 components, 7 people, 8 connections, 3 failure scenarios (each with 3 milestones,
credible decoy, unsafe action, consequences, recovery). Validated by world_validator.py. Actual Sim Hours world creation/validation is BLOCKED (see FAILURES.md).

## Evaluation context
Offline sales-cycle evaluation: 30 simulated prospects (seeded, deterministic), 4-week
cycle. Real output written to evals/sales_cycle_report.json. Not real customer results.

## What is intentionally NOT in context
- No real Sim Hours endpoints/methods/credentials.
- No invented customer records or test results.
- No paid APIs/subscriptions/services.
- No binding product pricing.