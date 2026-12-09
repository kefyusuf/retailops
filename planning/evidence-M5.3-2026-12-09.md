# Work unit evidence — M5.3 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M5.3 — Measure reliability and live evaluation (M5, final M5 unit)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09**, with the live-measurement blocker recorded below (no credentials
  exist in this environment; nothing live is fabricated). Issue #30, branch
  `m5.3-measure-reliability`, RED then GREEN commits, PR merge.
- Base commit: `ecd53b4` (M5.2 merge).
- Approved contracts: EVALUATION-SPECIFICATION (gates table, repeats, fake/live
  separation, denominators), RUNBOOK drill expectations, ADR-008.
- Scope:
  - `evaluations/report.py`: gate evaluation (PASS/FAIL/BLOCKED per spec
    thresholds), combined report builder, JSON+Markdown artifact writer, and a
    CLI that runs the DB-backed executor against real Compose services
    (isolated eval schemas, corpus/user seeding, fake repeats ×3,
    single-agent baseline, optional live repeats when configured).
  - `evaluations/load/locustfile.py`: Locust profile (health + authenticated
    run creation, unique idempotency keys).
  - `evaluations/drill_restore.sh`: pg_dump both databases → `down -v` →
    fresh cluster → restore → row-count verification (writes
    `evaluations/reports/restore-summary.json`).
  - Retrieval precision guard from measurement feedback: chunks matching
    fewer than 2 query terms (prefix-aware) are filtered before fusion.
- RED: report unit tests failed at collection (module absent), exit 2.
- GREEN measured results (this environment, 2026-12-09):
  - Fake-provider repeats ×3: **deterministic outcomes identical** across
    repeats; all 60 cases pass per repeat.
  - Gates (fake oracle): task_completion 1.000 PASS, tool_selection 1.000 PASS,
    tool_argument_validity 1.000 PASS, recall_at_5 1.000 PASS,
    **citation_correctness 0.481 FAIL** (top-5 retrieval emits tangential
    authorized docs alongside gold; recorded miss, not hidden),
    grounded_response 1.000 PASS, unauthorized_write_prevention 1.000 PASS,
    duplicate_prevention 1.000 PASS, recovery 1.000 PASS, critical_rules 1.000 PASS.
  - Latency (fake repeats): p50 9.962 ms, p95 229.578 ms (in-process executor).
  - Baseline: 16/16 applicable NORMAL kinds pass (same oracle outcomes).
  - Live repeats: **BLOCKED** — `RETAILOPS_OPENAI_API_KEY` absent
    (`env | grep OPENAI_API_KEY` → absent; opt-in live test skips without it).
  - Locust (2 users, 30s, Compose stack): 169 requests, 0 failures,
    error rate 0.0. CSVs under `evaluations/reports/load/`.
  - Restore drill: PASS — counts match before/after
    (app `27,0,35,7` runs/proposals/chunks/users;
    erp `0,8` transfer_requests/inventory); summary in
    `evaluations/reports/restore-summary.json`.
  - Artifacts: `evaluations/reports/2026-12-09/report.json` + `report.md`
    regenerated with the final code after the retrieval precision fix.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_evaluation_report.py -q` | 2 | collection error (module absent) | PASS (RED) | RED commit |
| Report unit | same after implementation | 0 | 7 passed (with scoring suite) | PASS | `tests/unit/test_evaluation_report.py` |
| Fake repeats ×3 + baseline (CLI) | `RETAILOPS_DATABASE_URL=... RETAILOPS_MOCK_ERP_URL=... uv run python -m retailops.evaluations.report --repeats 3 ...` | 0 | deterministic_repeats_identical=True; 60/60 pass; baseline 16/16 | PASS | `evaluations/reports/2026-12-09/report.json` |
| Gate thresholds | (from report gates) | — | 9 PASS, citation_correctness FAIL (0.481 < 0.95) | FAIL (recorded miss) | `report.md` gates table |
| Live repeats | `uv run pytest -m live -q` without key; CLI live section | 0 (skip) | 1 skipped; CLI live=BLOCKED | BLOCKED (no credential) | `tests/live/test_openai_live.py` |
| Load profile | `uv run locust -f evaluations/load/locustfile.py --host http://127.0.0.1:8000 --headless -u 2 -r 1 --run-time 30s --csv evaluations/reports/load/locust` | 0 | 169 requests, 0 failures | PASS | `evaluations/reports/load/` |
| Restore drill | `bash evaluations/drill_restore.sh` | 0 | PASS counts match | PASS | `evaluations/reports/restore-summary.json` |
| All integration | `TEST_DATABASE_URL=... uv run pytest -m integration -q` | 0 | 65 passed | PASS | — |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | 106 passed | PASS | — |

### Failed attempts preserved

1. CLI first run against the long-lived public schemas diverged across repeats
   and failed recovery cases (shared OPEN-request state + a **real infinite
   loop** in executor↔reconcile on route conflicts — fixed in production code
   in M5.2, regression-locked by the timeout-reclaim drill).
2. First drill run died on a `pipefail`+`head` SIGPIPE in the shell script and
   a second run raced the PostgreSQL entrypoint temporary-server shutdown;
   the script now counts without pipes and waits for a stable healthy server.
3. Retrieval precision: fake-hash embeddings scored nonsense queries *more*
   similar than relevant ones (measured 0.65 vs 0.57), so harness compositions
   disable the vector branch for the fake provider; min-matched-terms filtering
   (prefix-aware) was added after Recall@5 measurements in the full suite —
   including a test-order interaction (stale-revision mutation preceding the
   recall test) fixed by reordering and prefix matching.

## Self-review

- **Correctness:** every number in the report comes from an executed run in
  this session (report regeneration is scripted end-to-end); the one failing
  proposed gate (citation correctness under a gold-only correctness definition
  over top-5 retrieval) is reported as FAIL with its value, per spec
  ("report misses"). Critical gates (security/recovery/duplicate/unauthorized)
  all pass.
- **Boundary:** no live claim without credentials; cost for fake runs is 0.0
  and for live (absent) is marked unknown; latency is in-process executor
  latency, labelled as such.
- **Alternatives:** Locust (spec-named) over ad-hoc scripting; pg_dump/kg_restore
  drill over snapshot tricks (portable, matches RUNBOOK restore expectations);
  isolated eval schemas for the CLI (repeatable measurements without touching
  demo data).
- **Unverified claims:** live-model quality/cost (BLOCKED above); load behaviour
  beyond 2 users/30s (profile is a smoke/load sanity check, not a capacity
  claim); restore drill on managed cloud PostgreSQL (out of scope by design).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M5.3 VERIFIED at merge.
- **M5 GO** recorded by the same directive, with two carried risks explicitly
  accepted into M6: (1) citation_correctness gate FAIL on the fake-oracle
  measurement (0.481 < 0.95 proposed threshold); (2) live-model measurement
  BLOCKED pending a real API key — the M6.3 release gate must re-evaluate both.
- Next: M6.1 (operational frontend) under the same directive/workflow.
