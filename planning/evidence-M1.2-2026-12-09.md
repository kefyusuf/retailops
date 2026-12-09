# Work unit evidence — M1.2 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M1.2 — Mock ERP and scoped API (M1)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09** (continuous completion to sector standards). Issue #3, branch
  `m1.2-mock-erp-scoped-api`, RED commit then GREEN commit, PR merge to `main`.
- Base commit, tested tree, final commit: base `b04a26d` (M1.1 merge);
  final commits recorded in git log/PR.
- Approved contracts/ADR versions: API-CONTRACT, TOOL-CONTRACT (ERP semantics),
  DATA-MODEL (separate ERP database), ADR-001/006/007.
- Scope and changed paths:
  - Created: `apps/mock_erp/` service (`app.py`, `Dockerfile`);
    `retailops/infrastructure/{security,app_models,seed,erp_client}.py`;
    `retailops/application/{principal,canonical}.py`;
    `retailops/api/{auth,runs,dependencies,problems}.py`;
    `migrations/versions/0002_users_runs.py`;
    `infra/docker/postgres-init/001_databases.sql` (creates `mock_erp` DB on fresh volumes);
    tests `tests/unit/test_security.py`, `tests/contract/test_mock_erp_contract.py`,
    `tests/integration/test_scoped_runs_api.py`; this file.
  - Modified: `config.py` (auth_secret/token TTL/mock_erp_url), `api/app.py`
    (factory injection, correlation middleware, RFC 9457 handlers, routers),
    `domain/fixtures.py` (users loading), `compose.yaml` (mock-erp service, init mount,
    API env), `apps/api/Dockerfile` (ship fixtures for the seed CLI), `pyproject.toml`/
    `uv.lock` (httpx moved to runtime deps — the ERP client needs it in the image),
    `.env.example`, `migrations/env.py` (AppBase metadata).
- RED: unit security tests exit 2 (module absent); mock-ERP contract + scoped-runs
  integration tests exit 2 at collection against real PostgreSQL (modules absent).
- GREEN: security unit 4 passed; mock ERP contract 7 passed (incl. lifespan startup
  regression test); scoped runs API 5 passed; full integration set 14 passed;
  deterministic suite 33 passed. Compose smoke: fresh stack healthy, alembic
  `0002_users_runs (head)`, mock ERP seeded 4 stores, seed CLI created 7 users,
  token issued, `POST /runs` → 202 PENDING, scoped list returned the run.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED (unit) | `uv run pytest tests/unit/test_security.py -q` | 2 | `ModuleNotFoundError: retailops.infrastructure.security` | PASS (RED) | RED commit |
| RED (integration) | `TEST_DATABASE_URL=... uv run pytest tests/contract tests/integration/test_scoped_runs_api.py -q` | 2 | collection errors (mock_erp/app_models absent) | PASS (RED) | RED commit |
| Security unit | `uv run pytest tests/unit/test_security.py -q` | 0 | 4 passed (hash roundtrip, token expiry, tamper/wrong-secret rejection) | PASS | `tests/unit/test_security.py` |
| Mock ERP contract | `TEST_DATABASE_URL=... uv run pytest tests/contract/test_mock_erp_contract.py -q` | 0 | 7 passed (reads; create 201; same-key dedupe 200 same request_id; diff payload 409 OPERATION_KEY_CONFLICT; stale version 409; second OPEN 409; stock unchanged; lifespan startup) | PASS | `tests/contract/test_mock_erp_contract.py` |
| Scoped runs API | `TEST_DATABASE_URL=... uv run pytest tests/integration/test_scoped_runs_api.py -q` | 0 | 5 passed (401 unauthenticated, wrong-password 401, idempotent create 202/replay 200/conflict 409, cross-scope read 404 + filter 403, scoped list) | PASS | `tests/integration/test_scoped_runs_api.py` |
| Full integration | `TEST_DATABASE_URL=... uv run pytest -m integration -q` (all integration files) | 0 | 14 passed | PASS | `tests/integration/`, `tests/contract/` |
| Migration 0002 (compose) | `docker compose exec -T api alembic upgrade head` + `alembic current` | 0 | `0002_users_runs (head)` | PASS | `migrations/versions/0002_users_runs.py` |
| Seed + token + run (compose) | `docker compose exec -T -e RETAILOPS_SEED_PASSWORD=... api python -m retailops.infrastructure.seed`; `POST /auth/token`; `POST /runs` | 0 | seeded 7 users; token issued (209 chars); run created 202 PENDING | PASS | `retailops/infrastructure/seed.py` |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | 33 passed, 14 deselected | PASS | — |
| Lint/types/format | `uv run ruff check .`; `uv run ruff format --check .`; `uv run mypy apps/api/src apps/mock_erp/src` | 0 | clean; mypy strict 24 files | PASS | — |
| Static plan | `python scripts/validate_plan.py` | 0 | PASS | PASS | — |

### Failed attempts preserved

1. `POST /runs` initially returned 201; API-CONTRACT requires **202** — corrected
   (creation 202, idempotent replay 200). Caught by the RED-written test.
2. Mock ERP creation used `with session.begin():` after an autobegun read
   transaction → `InvalidRequestError`. Restructured to explicit commit/rollback
   flow with flush-time integrity mapping (dedupe/conflict/open-exists).
3. Container smoke exposed two production-only bugs the TestClient unit tests
   missed: `httpx` was a dev-only dependency but the ERP client imports it at
   runtime (moved to runtime deps), and `sessionmaker.get_bind()`/`.bind` do not
   exist (use `session.get_bind()`), plus the API image lacked `fixtures/` for the
   seed CLI. All fixed; a lifespan-startup regression test was added and the full
   Compose bootstrap re-proven (healthy services, seeded stores, 202 run).

## Self-review

- **Correctness:** ERP write semantics match TOOL-CONTRACT (dedupe by key+payload
  hash, stale-version rejection under deterministic-order row locks, one OPEN
  request per route via partial unique index, no stock movement). Scoped API
  derives principal server-side per request (DB role/regions), cross-scope reads
  are 404, cross-scope filters 403, idempotent run creation by (actor,key,digest).
- **Boundary:** mock ERP is a separate service+database; main app reaches it only
  via HTTP reads (store→region resolver port with injected impl for tests).
  No LLM/agent code exists yet — no write path is reachable from any model (M1.2 gate).
- **Idiomatic usage:** FastAPI `Annotated[..., Depends(...)]` dependencies,
  factory injection for sessions/resolver, SQLAlchemy 2 style, RFC 9457 problem
  bodies via exception handler, stdlib PBKDF2 + HS256 JWS (no crypto dependency).
- **Security:** identical 401 for unknown user/wrong password; tokens carry no
  role/region claims to forge; password hashes salted PBKDF2-600k; secrets via
  env/SecretStr only; seed passwords never in repository files.
- **Migration/rollback:** 0002 additive (users/regions/runs); downgrade drops the
  three tables (fresh-dev only, consistent with initial-migration policy).
- **Alternatives:** JWT library vs hand-rolled HS256 (chosen: tiny, audited
  primitives only — `hmac.compare_digest`, alg pinning); paseto rejected as
  non-standard here. Sync SQLAlchemy sessions in threadpool endpoints vs async
  (chosen: single psycopg driver for app+Alembic+checkpointer, M0.1 decision).
- **Unverified claims:** token revocation before expiry (role/region changes apply
  immediately since DB is reloaded, but password rotation does not invalidate
  outstanding tokens — documented limitation, revisit in M4.3 revoked-scope work);
  rate limiting on /auth/token (M4.3); ERP read timeouts at gateway level (M1.3).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M1.2 recorded
  VERIFIED in `planning/work-units.json` in this branch's GREEN commit.
- Next: M1.3 (typed tool gateway) under the same directive/workflow.
