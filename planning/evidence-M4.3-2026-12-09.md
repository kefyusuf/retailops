# Work unit evidence — M4.3 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M4.3 — Adversarial controls and failure matrix (M4, final M4 unit)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #24, branch `m4.3-adversarial-controls`, RED then GREEN commits, PR merge.
- Base commit: `0d9cfbc` (M4.2 merge).
- Approved contracts: THREAT-MODEL (T01-T12), VERIFICATION-CONTRACT (cancel only
  before write dispatch; RECONCILING), TEST-STRATEGY crash matrix, ADR-005/006.
- Scope: `application/cancellation.py` (CAS cancel, lease/attempt guards,
  proposal supersede, dispatch cascade) + `POST /runs/{id}/cancel`;
  claim guard for CANCELLED jobs; per-request DB principal already enforced
  now proven against revocation (API + executor recheck tests);
  `application/rate_limit.py` fixed-window limiter wired into `/auth/token`
  (429 + Retry-After); `infrastructure/redaction.py` wired into worker error
  findings; `docs/security/THREAT-TEST-MAP.md` (T01-T12 → evidence, meta-tested);
  malicious-document graph test (instruction text stays data). No new schemas.
- RED: unit redaction/rate-limit/threat-map + graph injection tests and the
  adversarial integration suite failed at collection (modules absent), exit 2.
- GREEN: redaction 2, rate limiter 1, threat map 1, graph injection included in
  agent suite (now 12 unit in file), adversarial integration 8 passed
  (cancel pending + worker blocked, cancel completed conflict, revoked scope
  403 with live token, auth rate limit 429, admin approve denied, executor
  revoked-approver fail-closed, timeout→reclaim exactly-once drill,
  lost-publish reconcile drill). Full suites: deterministic 93 passed,
  integration 63 passed (95 initially errored on a DB-not-ready race in the
  test harness itself — rerun after pg_isready: all green; recorded honestly).

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_redaction.py tests/unit/test_rate_limit.py tests/unit/test_threat_map.py tests/unit/test_agent_graph.py tests/integration/test_adversarial_controls.py -q` | 2 | collection errors (modules absent) | PASS (RED) | RED commit |
| Adversarial integration | `TEST_DATABASE_URL=... uv run pytest tests/integration/test_adversarial_controls.py -q` | 0 | 8 passed | PASS | `tests/integration/test_adversarial_controls.py` |
| All integration | `TEST_DATABASE_URL=... uv run pytest -m integration -q` (after pg_isready) | 0 | 63 passed | PASS | — |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | 93 passed, 64 deselected | PASS | — |
| Types/lint/format/static | mypy strict (59 files); ruff; validator | 0 | clean | PASS | — |

### Failed attempts preserved

1. First full-integration run: 2 failed / 61 errors because PostgreSQL was not
   yet accepting connections (fresh-volume init race in my shell sequencing,
   not product code). Single-test probe passed; rerun after `pg_isready`:
   63/63 green. Harness lesson recorded here (CI services use health gates).
2. UTC alias drift in the new cancel endpoint (`timezone` vs `UTC`) caught by
   ruff/mypy before any test run.

## Self-review

- **Correctness:** cancellation is CAS-guarded, refuses active leases and any
  started write attempt, cascades dispatch/proposal states; revoked regions
  apply on the very next request because principals/scopes are reloaded from
  PostgreSQL (API and executor alike); rate limiting counts attempts before
  credential verification; error findings are redacted before persistence.
- **Boundary:** threat map is meta-tested (all T01-T12 present, referenced test
  files exist) so coverage claims cannot silently rot. Residuals are explicit:
  T10 scanning/SBOM is the M6.2 release gate; T12 privileged-admin risk remains
  documented in THREAT-MODEL with manager-only approval as the mitigating split.
- **Alternatives:** in-process fixed-window limiter (chosen for single-instance
  demo; shared Redis limiter noted as deployment hardening in rate_limit.py);
  cancel-as-state-transition vs deleting rows (chosen: auditable terminal state).
- **Unverified claims:** distributed rate limiting across replicas (needs shared
  store at deployment); long-running dispatcher/reconciler process scheduling
  (M6.2); backup/restore drill (M5.3/M6.2).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M4.3 VERIFIED at merge.
- **M4 GO** recorded by the same directive. Critical deterministic gates:
  unauthorized/injection/uncertain-outcome suites above all pass (100% of the
  security-tagged integration cases in this unit).
- Next: M5.1 (telemetry/OTel) under the same directive/workflow.
