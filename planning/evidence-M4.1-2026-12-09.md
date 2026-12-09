# Work unit evidence — M4.1 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M4.1 — Policy gate and approval (M4)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #20, branch `m4.1-policy-approval`, RED then GREEN commits, PR merge.
- Base commit: `baad574` (M3.3 merge).
- Approved contracts: TOOL-CONTRACT write protocol (canonical payload + SHA-256,
  approval binds proposal/digest/approver/expiry, recheck at execution),
  VERIFICATION-CONTRACT states (WAITING_FOR_APPROVAL → PENDING on approval,
  REJECTED/FAILED terminals), THREAT T04/T06, PRD approval rules, ADR-006.
- Scope: migration 0006 (proposals/approvals); `application/approvals.py`
  (create with scope/policy-citation checks, single-CAS decision: self-approval,
  scope, digest, expiry; approve → run PENDING + new dispatch generation;
  reject → terminal REJECTED; expiry sweep); approvals API (manager pending
  queue, scoped read, digest-bound decision + publish); worker gate:
  generation-1 eligible candidate creates the proposal and parks the run at
  WAITING_FOR_APPROVAL (APPROVAL_REQUESTED event), approved generation
  revalidates candidate versions and terminates `approved`, stale versions
  supersede the proposal and fail the run. No ERP write path yet (M4.2).
- Design record: interrupt/resume is realised as a durable state-machine gate
  (WAITING_FOR_APPROVAL + new dispatch generation) rather than a LangGraph
  `interrupt()` call, because the decision arrives in an API transaction that
  must atomically create the resume dispatch; checkpoint state remains the
  recovery record either way.
- RED: approvals integration suite failed at collection (service absent), exit 2.
- GREEN: 11 approvals integration tests passed (digest/expiry/scope creation,
  self-approval, scope mismatch, digest mismatch, expiry marking, rejection
  terminal, concurrent single-winner, resume dispatch generation, expiry sweep,
  worker gate→approve→approved-resume, API flow incl. 403/409); full integration
  and deterministic suites green (see table). Compose smoke: transfer run →
  WAITING_FOR_APPROVAL with PENDING proposal (qty 26) → manager pending list →
  APPROVED (generation 2 published) → worker resume → COMPLETED.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `TEST_DATABASE_URL=... uv run pytest tests/integration/test_approvals.py -q` | 2 | collection error (approvals absent) | PASS (RED) | RED commit |
| Approvals integration | same after implementation | 0 | 11 passed | PASS | `tests/integration/test_approvals.py` |
| All integration | `TEST_DATABASE_URL=... uv run pytest -m integration -q` | 0 | 38 passed (at that point; recount in final gate run) | PASS | — |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | see final run | PASS | — |
| Compose gate smoke | fresh `docker compose up --build`, seed, POST transfer run, poll, manager approve, poll | 0 | WAITING_FOR_APPROVAL → proposal PENDING qty26 → APPROVED gen2 → COMPLETED; events RUN_STARTED/APPROVAL_REQUESTED/RUN_STARTED/RUN_COMPLETED | PASS | terminal output; `compose.yaml` |
| Types/lint/format/static | mypy strict; ruff; validator | 0 | clean in final gate run | PASS | — |

### Failed attempts preserved

1. Approval insert preceded the proposal flush → FK violation on first run;
   flush order fixed (proposal first, then approval row).
2. Evidence hashing rejected float retrieval scores in findings
   (`canonical` strictness is for approval digests): evidence hashing now
   float-sanitises, approval digest remains strict — the two hashes have
   different contracts, recorded here.
3. Gateway citation mapping used `vars()` on the slots `Citation` dataclass →
   production-only EXECUTION_ERROR caught by Compose smoke (unit tests used
   SimpleNamespace); fixed with `asdict`, and the graph retriever test now uses
   the real `Citation` type as a regression lock.
4. Worker dispatch-result mapping initially reported the gate-parked generation
   as FAILED; WAITING_FOR_APPROVAL is a successful generation outcome.

## Self-review

- **Correctness:** digest is over the exact canonical payload stored; decision
  CAS (approval.decision IS NULL + proposal PENDING) makes concurrent decisions
  single-winner; expiry is checked at decision time and by sweep; resume
  revalidates sku/stores/quantity/inventory versions against fresh tool data
  and supersedes on mismatch.
- **Boundary:** no write tool is reachable (gateway write still disabled; the
  executor arrives in M4.2 behind this gate); managers are enforced server-side
  (admin cannot approve — no blanket bypass, PRD); out-of-scope reads are 404.
- **Security:** self-approval, scope, digest, expiry, role, and concurrency all
  have dedicated negative tests (THREAT T04/T06).
- **Alternatives:** LangGraph `interrupt()` (rejected for this milestone, above);
  approval row created with proposal + CAS decision vs decision-row insert
  (chosen: DATA-MODEL shape with unique proposal binding).
- **Unverified claims:** executor-side recheck against live ERP versions is
  M4.2 (worker revalidation currently uses gateway reads, which is the same
  source the executor will use); approval notification UX is M6.1.

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M4.1 VERIFIED at merge.
- Next: M4.2 (idempotent executor + reconciliation) under the same directive/workflow.
