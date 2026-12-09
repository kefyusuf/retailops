# Work unit evidence — M4.2 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M4.2 — Idempotent executor and reconciliation (M4)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #22, branch `m4.2-idempotent-executor`, RED then GREEN commits, PR merge.
- Base commit: `a40bcbe` (M4.1 merge).
- Approved contracts: TOOL-CONTRACT write protocol (stable key from proposal id,
  attempt persisted before send, read-back verification, reconcile by key),
  VERIFICATION-CONTRACT V4/V5 + RECONCILING state, ADR-006/007, THREAT T05/T06.
- Scope: migration 0007 (operation_attempts + append-only attempt events);
  `application/executor.py` (durable intent → recheck approval/scopes/policy
  version → send → read-back verify; timeout/ambiguity → RECONCILING;
  `reconcile_operation` by-key recovery with same-key resend only when
  authoritatively absent); worker approved-resume delegates to the executor
  (M4.1 shortcut retained only when no executor is composed); Celery
  composition wires the executor. Gateway write tool stays disabled for
  agents — execution is server composition only.
- RED: executor integration suite failed at collection (module absent), exit 2.
- GREEN: 6 executor integration tests passed on real PostgreSQL + real mock ERP
  app — happy verified execution, duplicate execution returns same request id
  with exactly one ERP row, ERP-commit-then-timeout → RECONCILING →
  reconcile_operation VERIFIED with exactly one ERP row, stale inventory
  version fails closed (SUPERSEDED, zero ERP rows), stale policy version fails
  closed, worker→executor completion. Compose UC-03 smoke: transfer run →
  WAITING_FOR_APPROVAL → manager APPROVED (generation 2) → worker executor →
  COMPLETED; ERP holds exactly one OPEN request (qty 26), source stock unchanged
  (100), attempt VERIFIED with matching remote id.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `TEST_DATABASE_URL=... uv run pytest tests/integration/test_idempotent_executor.py -q` | 2 | collection error (executor absent) | PASS (RED) | RED commit |
| Executor integration | same after implementation | 0 | 6 passed | PASS | `tests/integration/test_idempotent_executor.py` |
| All integration | `TEST_DATABASE_URL=... uv run pytest -m integration -q` | 0 | see final gate run | PASS | — |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | see final gate run | PASS | — |
| Compose UC-03 smoke | fresh compose up, seed, transfer run, approve, poll, psql checks | 0 | COMPLETED; 1 OPEN ERP request qty26; stock 100 unchanged; attempt VERIFIED | PASS | terminal output |
| Types/lint/format/static | mypy strict; ruff; validator | 0 | clean in final gate run | PASS | — |

### Failed attempts preserved

1. First duplicate-execution design returned NOT_APPROVED on replay because the
   proposal had already transitioned to EXECUTED; executor now recognises the
   EXECUTED+VERIFIED pair and returns the same request id (idempotent replay).
2. Evidence hashing of agent findings containing float retrieval scores needed
   a float-safe hash copy (approval digests remain strict) — recorded in M4.1
   evidence and reused here via `dispatch.record_evidence`.

## Self-review

- **Correctness:** attempt intent is committed before the first send; retries
  reuse `op-<proposal_id>`; ERP atomic checks (versions/open-unique) are the
  last line of defence; success requires read-back hash match — no false
  success path exists in the code (unverified responses go RECONCILING).
- **Boundary:** gateway write tool remains disabled for every agent; executor
  is reachable only from worker composition after a manager CAS approval;
  rechecks (approval digest, both scopes, policy version) run at execution.
- **Alternatives:** inline reconcile-on-timeout (rejected: first ambiguous
  outcome must surface RECONCILING honestly; recovery is the explicit
  reconcile operation); automatic retry loops (rejected: TOOL-CONTRACT allows
  resend only after authoritative by-key absence).
- **Unverified claims:** timeout-after-commit against a real remote ERP over a
  network (simulated at the transport boundary against the real ERP app/DB —
  the strongest local proof available); worker-kill mid-send drill is M4.3/M5.3.

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M4.2 VERIFIED at merge.
- Next: M4.3 (adversarial controls + failure matrix) under the same directive/workflow.
