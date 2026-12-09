# Work unit evidence — M2.3 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M2.3 — Durable job dispatch and run events (M2, final M2 unit)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #11, branch `m2.3-durable-dispatch`, RED then GREEN commits, PR merge.
- Base commit: `44afeb3` (M2.2 merge).
- Approved contracts: ARCHITECTURE process/consistency (durable dispatch row +
  publish after commit, reconciler, lease+fencing, no txn across external calls),
  API-CONTRACT SSE, VERIFICATION-CONTRACT states, ADR-007.
- Scope: migration 0003 (dispatch_jobs/run_events/evidence_records);
  `application/dispatch.py` (claim/renew/complete CAS, append_event with run-row
  lock, evidence recording, reconciler); `application/run_worker.py`
  (claim→start→execute→fenced persist in one transaction);
  `infrastructure/celery_app.py` (late-ack task, publisher factory);
  runs API now creates run+dispatch atomically and publishes after commit;
  SSE replay endpoint; Compose `worker` service. Dispatcher polling loop is the
  reconciler function invoked by tests/smoke — a standalone dispatcher process
  remains future scheduling work, not claimed here.
- RED: integration suite failed at collection (dispatch module absent), exit 2.
- GREEN: 6 durable-dispatch integration tests passed on real PostgreSQL;
  Compose smoke: fresh stack (5 services healthy), migration `0003 (head)`,
  seeded users, POST run 202 → Celery worker executed via Redis against mock ERP
  over HTTP → COMPLETED in ~2s → SSE replay returned RUN_STARTED/RUN_COMPLETED.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `TEST_DATABASE_URL=... uv run pytest tests/integration/test_durable_dispatch.py -q` | 2 | collection error (dispatch absent) | PASS (RED) | RED commit |
| Durable integration | same after implementation | 0 | 6 passed (create+publish capture, claim/fence/stale renew, reconciler republish, worker persist events+evidence, duplicate delivery ALREADY_COMPLETED single RUN_STARTED, SSE replay + scope 404) | PASS | `tests/integration/test_durable_dispatch.py` |
| Compose async smoke | `docker compose up -d --build`; alembic exec; seed exec; curl POST /runs; poll GET; curl SSE | 0 | run COMPLETED; worker log shows task received + ERP HTTP 200s + succeeded; SSE ids 1-2 replayed | PASS | terminal output; `compose.yaml` |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | see final run output | PASS | — |
| Types/lint/format | mypy strict (41 files), ruff check/format (regen), validator | 0 | clean | PASS | — |

### Failed attempts preserved

- Mypy strict flagged SQLAlchemy `Result.rowcount` typing, bare `dict`/`list`
  model annotations, and Celery's untyped module — annotated/cast/ignored with
  reasons; no runtime behaviour changes.
- No functional failures in the dispatch design itself: the first full
  integration run passed 6/6 after type fixes.

## Self-review

- **Correctness:** run+dispatch commit atomically; broker publish only after
  commit (failure leaves the row for the reconciler — the API still returns 202);
  duplicate/late deliveries claim nothing once COMPLETED; stale workers fail
  fence-checked renewal before any persist (rollback); event sequences are
  monotonic under the run-row lock.
- **Boundary:** Redis is transport only (no business state in broker payloads
  beyond run_id/generation); worker rebuilds principal from DB rows, never from
  the message; graph tools remain the only ERP path.
- **Alternatives:** Celery+Redis per ratified stack vs arq/dramatiq (retained
  per M0.1); reconciler as function + explicit invocation (standalone dispatcher
  loop deferred — recorded above, not hidden); events persisted synchronously in
  the worker transaction vs outbox relay (single-writer-per-run lease makes the
  direct append correct).
- **Unverified claims:** broker-loss recovery over time (reconciler function
  proven; a long-running dispatcher process is deployment scheduling in M6.2);
  worker kill -9 mid-execution drill is part of the M4.3/M5.3 failure matrix.

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M2.3 VERIFIED at merge.
- **M2 GO** recorded by the same directive.
- Next: M3.1 (document ingestion/versioning + synthetic corpus) under the same workflow.
