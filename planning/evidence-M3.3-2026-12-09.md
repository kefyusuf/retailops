# Work unit evidence — M3.3 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M3.3 — Checkpoints and memory lifecycle (M3, final M3 unit)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #18, branch `m3.3-checkpoint-memory`, RED then GREEN commits, PR merge.
- Base commit: `b2dd57f` (M3.2 merge).
- Approved contracts: MEMORY-SPECIFICATION (classes/retention, graph-version rule,
  history is never authority), VERIFICATION-CONTRACT, ADR-002/007.
- Scope: `langgraph-checkpoint-postgres` dependency; migration 0005
  (sessions/episodic_refs); `application/memory.py` (scoped record/list/recall,
  retention purge, in-transaction helpers for the worker);
  `application/checkpoint_guard.py` (current version + compatibility assert);
  graph `GRAPH_VERSION` stamping + `CheckpointedGraph` context wrapper;
  worker pre-execution compatibility check, graph_version persistence,
  episode/session recording on completion; Celery composition returns the
  checkpointed graph when a session factory is present.
- RED: checkpoint/memory integration tests failed at collection
  (`GRAPH_VERSION` absent), exit 2.
- GREEN: 4 integration tests passed — durable restart (new saver+graph instance
  reads intent/findings/graph_version for the thread), incompatible version
  rejected (v999 vs current), memory isolation + stale exclusion + purge,
  worker-with-checkpointer completion (run COMPLETED, graph_version persisted,
  episode recorded). All integration suites 38 passed; deterministic 88 passed.
  Compose smoke: fresh stack, migration 0005 head, POST run → COMPLETED,
  `checkpoints` rows for thread = 5, episodic_refs = 1, run graph_version=graph-v1.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `TEST_DATABASE_URL=... uv run pytest tests/integration/test_checkpoint_memory.py -q` | 2 | ImportError (GRAPH_VERSION absent) | PASS (RED) | RED commit |
| Checkpoint/memory integration | same after implementation | 0 | 4 passed | PASS | `tests/integration/test_checkpoint_memory.py` |
| All integration | `TEST_DATABASE_URL=... uv run pytest -m integration -q` | 0 | 38 passed | PASS | — |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | 88 passed, 39 deselected | PASS | — |
| Compose checkpoint smoke | `docker compose up -d --build` + seed + POST /runs + psql counts | 0 | COMPLETED; checkpoints=5, episodic_refs=1, graph-v1 | PASS | terminal output; `compose.yaml` |
| Types/lint/format/static | mypy strict (53 files); ruff; validator | 0 | clean | PASS | — |

### Failed attempts preserved

1. Memory test referenced a non-existent run id — the FK correctly rejected it;
   the test now seeds a real run row (FK behaviour is a feature, not noise).
2. Worker pre-check treated LangGraph's plain-graph `ValueError("No checkpointer
   set")` as incompatibility, failing previously-green durable tests. The guard
   now fails closed only on genuine `incompatible` errors (regression covered by
   the full integration suite going green again).
3. A scripted edit briefly broke `memory.purge_expired` parentheses (caught by
   ruff/mypy immediately, rewritten cleanly).

## Self-review

- **Correctness:** checkpoint thread_id is the run_id everywhere (coordinator,
  saver, worker); restart reads back the exact supervisor intent/findings;
  incompatible versions cannot resume silently. Memory recall is owner-scoped in
  SQL and expiry-filtered; purge physically deletes expired episodes and
  30-day-inactive sessions.
- **Boundary:** checkpoint is recovery state only — run/approval/business truth
  stays in app tables (worker re-reads principal, run row, and revalidates fence
  before persisting). Episodes/sessions carry summaries/references, never stock
  or policy authority (MEMORY-SPECIFICATION).
- **Alternatives:** sync `PostgresSaver` in the sync worker (chosen; async saver
  would force an async execution path for no M3 benefit); saver tables live in
  the app database public schema via `setup()` (LangGraph-owned DDL, not our
  Alembic chain — recorded, cleanup by thread in tests).
- **Unverified claims:** mid-node kill/resume semantics beyond state read-back
  (nodes are idempotent reads; writes arrive in M4 with replay-safe executor);
  retention enforcement as a scheduled job (purge function proven; scheduling is
  ops work in M6.2 runbook territory).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M3.3 VERIFIED at merge.
- **M3 GO** recorded by the same directive.
- Next: M4.1 (policy gate + approval) under the same directive/workflow.
