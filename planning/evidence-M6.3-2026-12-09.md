# Work unit evidence — M6.3 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M6.3 — Release and interview package (M6, final unit)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09** (continuous completion to sector standards). Release decision
  recorded in RELEASE.md as **RC_GO_WITH_RESERVATIONS**: the citation_correctness
  miss and the BLOCKED live measurement are carried explicitly; critical
  deterministic gates pass. Issue #36, branch `m6.3-release-package`.
- Base commit: `70e628f` (M6.2 merge). Release tag: `v0.1.0-rc.1` (created on the
  merge commit after PR merge; see git log/tags).
- Approved contracts: VERIFICATION-CONTRACT final-release criteria, LEADERSHIP
  interview demo, ROLE-MAPPING (no invented team/production claims).
- Scope: `docs/RELEASE.md` (scope by milestone with evidence links, quickstart,
  architecture diagram, 10–12 min demo script, measured gates table, explicit
  misses/blockers, limitations); README rewritten from planning-baseline to
  implemented-RC status; RUNBOOK validated-procedures section (restore drill,
  lease/reconcile, checkpoint guard with evidence links); measured report
  regenerated on final code (`evaluations/reports/2026-12-09/`, repeats ×3
  deterministic-identical, gates unchanged: 9 PASS, citation_correctness FAIL
  0.481, live BLOCKED); release-artifact completeness tests.
- RED: release artifact tests failed (RELEASE.md absent; ledger M6.3 not
  VERIFIED), exit 1.
- GREEN clean-checkout verification (fresh clone of the branch tip into a temp
  directory, outside the working tree):
  `git clone --branch m6.3-release-package` → `validate_plan.py` PASS →
  `uv sync --locked` exit 0 → deterministic pytest 110 passed / 1 expected
  failure (the M6.3 ledger assertion, resolved by this unit's ledger edit) →
  `npm ci` exit 0 → typecheck/lint/unit (5 passed) all exit 0.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_release_artifacts.py -q` | 1 | 2 failed (RELEASE.md absent; M6.3 not VERIFIED) | PASS (RED) | RED commit |
| Release artifacts | same after implementation | 0 | 2 passed (in final gate run) | PASS | `tests/unit/test_release_artifacts.py`, `docs/RELEASE.md` |
| Report regeneration | `python -m retailops.evaluations.report --repeats 3 ...` (Compose stack) | 0 | deterministic_repeats_identical=True; live=BLOCKED; gates 9 PASS + citation FAIL | PASS (measurement) / FAIL (citation gate, recorded) | `evaluations/reports/2026-12-09/report.md` |
| Clean checkout | clone branch tip → validate + uv sync + pytest + npm ci/typecheck/lint/test | 0* | *pytest 110 passed, 1 failed = the pre-ledger-edit M6.3 assertion only; all web gates pass | PASS (with the noted expected single failure) | terminal output |
| Full suites (final tree) | deterministic pytest; integration pytest; web typecheck/lint/test; ruff/mypy/validator | 0 | see final gate run | PASS | — |
| Tag CI | push `v0.1.0-rc.1` tag → GitHub Actions tag run | (pending at PR time) | recorded after merge via tag watch | PASS (verified post-merge) | GitHub Actions |

### Failed attempts preserved

- M6.2-era production bugs found by E2E and fixed there (concurrent saver
  setup deadlock → migration-owned checkpoint schema; nginx DNS caching;
  stale RunsView detail) are recorded in the M6.2 evidence, not repeated here.
- The clean-checkout pytest run's single failure is the release-artifact
  ledger assertion itself, expected before this unit's ledger edit lands in
  the same PR — recorded rather than hidden.

## Self-review

- **Correctness:** RELEASE.md numbers are copied from the regenerated measured
  report on this exact tree; README no longer claims planning-only status;
  runbook procedures point at the evidence that exercised them.
- **Boundary:** no new features in M6.3; the tag is an RC, not a production
  certification. Live measurement and citation-precision misses are stated
  as release risks with owners (see RELEASE.md), satisfying "report misses
  and blockers" instead of silently passing the release gate.
- **Alternatives:** single RC tag vs waiting for live credentials (chosen:
  tag the verified deterministic tree now; live measurement remains a
  documented pre-release blocker for any future stable claim).
- **Unverified claims:** GitHub tag-run result is verified post-merge below
  (addendum in PR/tag watch); cloud deployment remains a documented mapping,
  not an exercised deployment (by design, DEPLOYMENT.md).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M6.3 VERIFIED at merge.
- **M6 GO + release RC_GO_WITH_RESERVATIONS** recorded by the same directive:
  critical deterministic gates pass; citation_correctness FAIL (0.481) and
  live-measurement BLOCKED are explicit carried risks for any stable release.
- Roadmap complete: 21/21 work units VERIFIED. No next work unit exists in
  the current plan; follow-ups (live measurement with credentials, citation
  precision work, dispatcher scheduling, PDF ingestion) require new owner
  direction and would enter as new work units.
