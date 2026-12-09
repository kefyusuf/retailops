# Product requirements (PRD)
Status: proposed baseline. Scope: one fictional retailer, region-scoped users. Target: portfolio demonstration of agentic AI technical leadership, not ERP replacement.

## Problem and actors
Operations analysts manually correlate store inventory, sales and policy documents. Managers need an inspectable recommendation, a safe approval process and a reliable transfer-request record. Analyst: investigate and propose in assigned stores. Regional manager: review proposals and approve/reject for assigned stores; cannot approve own proposal. Admin: manage fixture users and ingest policy revisions; no blanket execution bypass. Auditor: read permitted evidence without writes.

## Requirements
| ID | Requirement | Acceptance |
|---|---|---|
| FR-01 | Inventory risk analysis | Calculate coverage from typed 7-day sales and current stock; show missing/zero-sales data explicitly. |
| FR-02 | Sales investigation | Compare equal complete periods in store local timezone; return supported findings and distinguish hypotheses from causes. |
| FR-03 | Policy retrieval | Return authorized active policy version and cited passages; abstain if evidence is missing/conflicting. |
| FR-04 | Governed request | Calculate and propose transfer; separate human approval; recheck inputs; create only a transfer-request record in mock ERP. |
| FR-05 | Workflow visibility | Persist runs, status, scoped event stream, evidence, and approval history; expose terminal and uncertain outcomes. |
| FR-06 | Recovery | Resume interrupted runs and reconcile uncertain external results without duplicate side effects. |
| FR-07 | Evaluation | Deterministic tests and reproducible opt-in model evaluation with baseline comparison. |
| FR-08 | Observability | Correlation IDs, traces, error codes, provider/model, tokens and estimated cost; no sensitive prompts in default logs. |
| FR-09 | Auth | Server-enforced role + store scope on all endpoints, tools, retrieval, approvals and events. |
| FR-10 | Portability | Reproducible local Compose demo; replaceable provider interfaces and documented cloud mapping. |

## Business rules (synthetic, owner review)
- Timezone Europe/Istanbul; store all timestamps UTC. Dates are business-day labels. Use complete days only, default window seven days and immediately preceding seven days; max 90 days per query. Currency TRY, integer kuruş, units nonnegative integers. No floating point money.
- Coverage = current available units / mean daily units sold over seven complete days. Flag below 3 days. Zero sales => coverage undefined (not infinite risk or zero); missing days => insufficient evidence. Returns are not included in fixture units sold.
- Sales decline = (current - previous) / previous; flag <= -20%; if previous is zero return undefined relative change. Report availability association, not causation.
- Transfer recommendation: source must retain ceil(7 × source daily sales), at least 5 units. Target desired = ceil(7 × target daily sales); suggested qty = min(source excess, target shortage, 50). Both stores same authorized region; positive qty only; no transfer if missing sales or stock evidence. Request does not reserve or move stock. Mock ERP accepts at most one open request per SKU/source/target, enforced atomically.
- Manager distinct from proposer; both scoped to source and destination; approval expires after 30 minutes; any payload, policy version or inventory version change invalidates approval. Rejection never writes. Recheck at execution and fail closed if authoritative state changed. Mock ERP must atomically compare expected inventory versions at request creation.

## Boundaries
No payment/refund execution, production ERP, real customer data, multi-tenancy, Kubernetes, microservice decomposition, autonomous policy editing, arbitrary SQL or tools, fine-tuning, MCP or advanced forecasting. Return-policy documents are read-only knowledge. UI is operational, not full retail administration. Six lightweight screens; no charting platform or enterprise SSO implementation. One live provider is required for measured release; local provider and additional cloud adapters optional.

## Release
All three use cases verified, critical deterministic gates pass, 60 designed cases evaluated per specification, live-provider evidence separate from fake-provider tests, reproducible demo and clear limitations. Estimate 21 focused workdays as an aggressive planning target, not a delivery promise; model quality and integration may extend it.
