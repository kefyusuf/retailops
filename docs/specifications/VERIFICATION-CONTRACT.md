# Verification and completion
## Run states
PENDING -> RUNNING -> COMPLETED | FAILED | WAITING_FOR_APPROVAL | CANCELLED | RECONCILING. WAITING_FOR_APPROVAL -> PENDING (approved dispatch) | REJECTED | CANCELLED | FAILED (expired/stale). RECONCILING -> COMPLETED | FAILED (only confirmed no write or confirmed rejection) or remains RECONCILING with escalation. Cancel allowed before write dispatch only. Terminal transitions compare-and-set, no silent reopen. Persist reason codes and state history. A model's assertion is not a state transition.

## Gates
V1 schema and scope; V2 deterministic calculations and evidence; V3 policy decision and human approval for write; V4 current preconditions and idempotency; V5 authoritative read-back; V6 persisted result/audit. Read-only skips V3–V5 as applicable; record N/A not PASS. Failure before write => FAILED with reason; missing evidence may produce completed read-only abstention with outcome INSUFFICIENT_EVIDENCE; ambiguous write => RECONCILING. No claim of successful stock movement; only verified request creation.

## Delivery gates
Per work unit: RED/precondition, GREEN targeted checks, full required checks, self-review, traceable evidence, no unapproved scope. Per milestone: all WUs accepted, regression suite, applicable integration/security gates, documentation updated, owner GO. Final release: all critical deterministic negative cases pass, live evaluation report with denominators and measured thresholds, failure drill evidence, clean bootstrap, runbook, no unresolved critical risk. Missing test prerequisites => BLOCKED; report actual command and error. If quality threshold misses, no release claim; owner may approve a new ADR with explicit rationale without silently weakening security invariants.
