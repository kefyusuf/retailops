# Work unit evidence — M5.2 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M5.2 — Evaluation harness and baseline (M5)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #28, branch `m5.2-evaluation-harness`, RED then GREEN commits, PR merge.
- Base commit: `686e284` (M5.1 merge).
- Approved contracts: EVALUATION-SPECIFICATION (metrics table, denominators,
  Wilson, empty=N/A, fake/live separation, baseline comparison), ADR-008.
- Scope: `retailops/evaluations/{models,binder,scoring,runner,fake_erp,executors,db_executor}.py`.
  Binder maps all 60 cases explicitly (actor defaults IST analyst per setup notes).
  InProcessExecutor runs NORMAL/AMBIGUOUS kinds deterministically against the
  fixture ERP handler; DbBackedExecutor executes workflow/security/recovery/
  RAG-mutation kinds against real PostgreSQL + mock ERP services; SingleAgentBaselineExecutor
  runs applicable NORMAL kinds without graph routing for comparison.
  Retrieval in the harness runs FTS-only when the embedding provider is the
  fake (hash embeddings carry no semantics — measured: nonsense queries scored
  higher cosine similarity than relevant ones); `use_vector` is a RetrievalService
  composition choice, default True for real providers.
- RED: scoring/binder suite failed at collection (package absent), exit 2.
- GREEN: scoring unit 5 passed (Wilson bounds, denominators, tool-validity,
  empty-denominator=None, binder spot checks); full integration: **all 60 cases
  passed** on DbBackedExecutor (metrics asserted: unauthorized-write-prevention,
  recovery, critical-rules all 1.0; Recall@5 ≥ 0.85) and the single-agent
  baseline passed all applicable NORMAL kinds (excluding workflow 16–18 and
  status 15 by design). Deterministic suite green (see final gate run).

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_evaluation_scoring.py -q` | 2 | collection error (package absent) | PASS (RED) | RED commit |
| Scoring unit | same after implementation | 0 | 5 passed | PASS | `tests/unit/test_evaluation_scoring.py` |
| Full 60 integration | `TEST_DATABASE_URL=... uv run pytest tests/integration/test_evaluation_full.py -q` | 0 | 2 passed (all-60 + baseline); failures dict empty | PASS | `tests/integration/test_evaluation_full.py` |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | see final gate run | PASS | — |
| Types/lint/format/static | mypy strict; ruff; validator | 0 | clean in final gate run | PASS | — |

### Failed attempts preserved

1. A hung full-suite run was traced (py-spy) to an executor↔reconcile infinite
   loop: a route-level OPEN_REQUEST_EXISTS from an earlier case sharing the ERP
   database made reconcile resend forever. Fixed in production code
   (send-path conflicts fail closed instead of resending) and harness cases now
   clean up their ERP rows for isolation. This was a real bug found by the
   harness — exactly its purpose.
2. JSONB ACL cast double-encoding and AND-tsquery misses (fixed in M3.2, reused
   here); fake-embedding vector noise initially swamped FTS rankings
   (measured similarities above) — harness compositions disable the vector
   branch for the fake provider, documented in RetrievalService.
3. Test-schema isolation: SQLAlchemy `checkfirst` saw public tables and skipped
   creating disposable-schema tables (fixed in M3.1 fixtures, pattern reused).

## Self-review

- **Correctness:** every case id has an explicit reviewed binding (no silent
  skips — unimplemented kinds return passed=None and the acceptance test asserts
  zero such outcomes); metrics use spec denominators with empty=N/A; Wilson
  intervals computed; fake and live reports are separate report kinds.
- **Boundary:** harness is evaluation code over the same services/ports as
  production paths (gateway, graph, approvals, executor, retrieval) — no
  parallel reimplementation of business logic except the single-agent baseline,
  which deliberately reuses the same tools/domain.
- **Alternatives:** per-case isolation by ERP-row cleanup vs fresh schemas per
  case (chosen: cleanup of eval-created requests; schemas stay module-scoped
  for speed); doc-level Recall@5 in the harness vs chunk-level gold sets
  (binder records gold document ids from the catalog's expected text; chunk-level
  gold refinement is M5.3 report work if live runs happen).
- **Unverified claims:** live-model metrics (M5.3 BLOCKED without a key);
  baseline-vs-multiagent quality differences under a real model (fake runs are
  deterministic oracles, not quality evidence).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M5.2 VERIFIED at merge.
- Next: M5.3 (measure reliability: fake repeats, Locust load profile, restore
  drill, measured report; live repeats BLOCKED without credentials) same workflow.
