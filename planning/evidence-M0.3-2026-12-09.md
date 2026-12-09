# Work unit evidence — M0.3 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M0.3 — Compose and CI foundation (M0 Foundation, final M0 unit)
- Owner / acceptance decision: **Owner accepted 2026-12-09**; M0.3 recorded VERIFIED in
  `planning/work-units.json`. The separate **owner M0 GO** decision (milestone end) has
  not been given yet and is not claimed here. The owner also approved the per-work-unit
  issue/branch/PR workflow and chose a public MIT-licensed GitHub repository (`retailops`);
  the post-push CI addendum at the end of this record closes the remote-CI BLOCKED gate.
- Base commit, tested tree, final commit: no commit exists (owner-deferred first commit,
  M0.1 D-4); local empty `retailops` git repo, all files untracked. No AI attribution.
- Approved contracts/ADR versions: M0.1-ratified baseline; DEPLOYMENT (digest pinning,
  named volume, loopback, migrations once via explicit command), TEST-STRATEGY
  (deterministic + bounded integration CI), ADR-001/003/007/009.
- Scope and changed paths:
  - Created: `compose.yaml`; `apps/api/Dockerfile`; `alembic.ini`; `migrations/env.py`,
    `migrations/script.py.mako`, `migrations/versions/0001_initial.py`;
    `tests/integration/test_db_smoke.py`; `.github/workflows/ci.yml`; this evidence file.
  - Modified: `pyproject.toml` + `uv.lock` (added ratified-stack deps sqlalchemy,
    alembic, psycopg[binary] — required by the migration/DB-smoke deliverables);
    `apps/api/src/retailops/config.py` (database_url setting);
    `apps/api/src/retailops/api/health.py` (real DB readiness, 503 semantics);
    `tests/unit/test_health.py` (readiness expectations updated to the M0.3 contract);
    `.env.example` (local Compose demo variables, labelled placeholders);
    `CONTRIBUTING.md` (Compose/migration/smoke commands).
  - Explicitly not created (later milestones per DEPLOYMENT target profiles):
    worker/dispatcher services, mock ERP, web frontend, telemetry profile,
    `Makefile` target commands, business tables/migrations beyond the initial
    extension migration.
- RED test or documented precondition, expected failure and actual output:
  `test_health_ready_without_database_is_503` written first → `uv run pytest
  tests/unit/test_health.py -q` exit **1** (ready returned 200; `check_database`
  missing). Integration precondition before any DB existed: `uv run pytest -m
  integration -q` → 1 skipped (no URL) — recorded as BLOCKED evidence, not a pass.
- GREEN targeted results: unit suite 12 passed; fresh Compose stack healthy
  (postgres/redis/api), migration `0001_initial (head)`, integration smoke 1 passed
  against live PostgreSQL 18.7 + pgvector 1.0.0.
- Regression, integration, security and other required gates: full deterministic
  suite re-run after Compose work; real-container evidence (below) instead of mocks
  for DB behaviour. Remote GitHub Actions execution: **BLOCKED** — workflow authored,
  SHA-pinned and YAML-validated, and every step command proven locally, but no CI run
  has executed (no remote/commit/push directed by owner yet). It is not claimed PASS.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED: readiness without DB | `uv run pytest tests/unit/test_health.py -q` (before implementation) | 1 | 2 failed (200 instead of 503; `check_database` missing), 2 passed | PASS (RED demonstrated) | `tests/unit/test_health.py` |
| Precondition: integration without DB | `uv run pytest -m integration -q` (no URL, local) | 0 | 1 skipped, 12 deselected — skip ≠ pass | BLOCKED (precondition state) | `tests/integration/test_db_smoke.py` |
| CI-skip guard | `CI=true uv run pytest -m integration -q` (no URL) | 1 | 1 failed with explicit "not set in CI" — job cannot pass by skipping | PASS | `tests/integration/test_db_smoke.py` |
| Deterministic suite | `uv sync --locked` (39 packages); `uv run ruff check .`; `uv run ruff format --check .`; `uv run mypy apps/api/src`; `uv run pytest -m "not live and not integration and not e2e" -q` | 0 (each) | ruff clean; 79 files formatted; mypy strict clean (5 files); **12 passed, 1 deselected**, 1 warning (Starlette httpx deprecation, carried from M0.2) | PASS | `pyproject.toml`, `uv.lock` |
| Fresh local bootstrap | `docker compose down -v` → `cp .env.example .env` → `docker compose config -q` → `docker compose up -d --build` | 0 (final run) | postgres+redis+api Up (healthy); ports loopback-only (127.0.0.1:5432/6379/8000); `.env` correctly absent from `git status` (git-ignored), removed after evidence | PASS | `compose.yaml` |
| Health + readiness (DB up) | `curl -i http://127.0.0.1:8000/health/live`; `.../health/ready` | 0 | live 200 `{"status":"ok"}`; ready 200 `{"status":"ready","checks":{"config":"ok","database":"ok"}}` | PASS | `apps/api/src/retailops/api/health.py` |
| Explicit migration | `docker compose exec -T api alembic upgrade head`; `... alembic current` | 0 | `Running upgrade -> 0001_initial`; current `0001_initial (head)` | PASS | `migrations/versions/0001_initial.py` |
| DB extension smoke (integration) | `TEST_DATABASE_URL=postgresql://retailops:<demo>@127.0.0.1:5432/retailops uv run pytest -m integration -q` | 0 | **1 passed**: SELECT 1, `vector` extension present, cosine self-distance 0.0 | PASS | `tests/integration/test_db_smoke.py` |
| Server/extension versions | `docker compose exec -T postgres psql -U retailops -d retailops -tAc "SELECT version();"` / `extversion` | 0 | PostgreSQL **18.7**; pgvector extversion **1.0.0** | PASS | terminal output |
| Readiness fails without DB | `docker compose stop postgres` → `curl http://127.0.0.1:8000/health/ready` and `/health/live`; `docker compose start postgres`; re-curl | 0 | ready **503** `database:"unavailable"` while live stays 200; ready recovers to 200 after restart; `redis-cli ping` → PONG | PASS | `health.py` |
| CI workflow definition | ephemeral `uv run --with pyyaml python -c yaml.safe_load(...)` | 0 | jobs deterministic (7 steps) + integration (5 steps); `permissions: contents: read`; actions pinned by full SHA (checkout v7.0.1 `3d3c42e…`, setup-uv v10.4.2 `36300ba…`) | PASS (definition) | `.github/workflows/ci.yml` |
| Remote CI execution | — | — | No remote configured; no commit/push directed by owner (M0.1 D-4) | **BLOCKED** | this record |
| Static plan regression | `python scripts/validate_plan.py` | 0 | PASS (at implementation M0.3 pending; re-run after owner acceptance PASS with M0.1+M0.2+M0.3 VERIFIED) | PASS | `scripts/validate_plan.py` |
| Secrets audit | `git status --short`; `grep` review of created files | 0 | Only labelled local-demo placeholders (`change-me-local-demo-only`) and an ephemeral CI service password for a throwaway container; local `.env` git-ignored and deleted after run; no real secret committed (no commits exist) | PASS | `compose.yaml`, `.env.example`, `ci.yml` |
| Live-model / e2e | — | — | Out of scope until M2/M5/M6 | N/A | ROADMAP |

### Failed attempts preserved

1. First fresh `docker compose up` failed: postgres exited 1 — PostgreSQL 18+ images
   require the volume mounted at `/var/lib/postgresql` (versioned subdirectory layout),
   not `/var/lib/postgresql/data`. Fixed in `compose.yaml` (with explanatory comment),
   `down -v`, fresh up succeeded. This is now documented in CONTRIBUTING.
2. Earlier (M0.2) stale-install and validator `.venv` scan failures remain recorded in
   the M0.2 evidence and were not repeated: this unit's clean sync came from the lock.

## Self-review

- **Correctness:** readiness semantics now match API-CONTRACT exactly — live ≠ ready;
  DB unreachable/not-configured ⇒ 503 with per-check detail, proven live by stopping
  the real container. Migration is idempotent (`CREATE EXTENSION IF NOT EXISTS`) and
  the integration test verifies the extension functionally (operator query), not just
  its catalog row. Image versions verified in-container (PG 18.7 / pgvector 1.0.0),
  not merely by tag.
- **Boundary and scope:** only the M0.3 deliverables. Redis is composed and proven
  reachable (PONG/healthcheck) but intentionally unused by application code until
  M2.3 — recorded here so no one mistakes presence for integration. No worker, mock
  ERP, web, telemetry, Makefile or business schema was smuggled in.
- **Idiomatic usage:** stock Alembic layout (env.py reads the URL from application
  Settings, never from a committed ini value); psycopg 3 sync driver serving both
  readiness checks (short-lived connection, 2s timeout, no pool to leak) and Alembic;
  SQLAlchemy sync engine via `NullPool` for migrations; uvicorn factory command reused
  inside the image; Compose healthchecks with `service_healthy` gating.
- **Error paths:** missing DB URL → Settings-valid but readiness `not_configured`/503;
  unreachable DB → `unavailable`/503 (connection errors swallowed to a check value,
  no exception leak, no URL/secret in response body); migration without URL refuses to
  run with an explicit RuntimeError; CI integration without URL fails instead of skipping.
- **Auth/security:** all ports loopback (host and CI service alike); API image runs as
  unprivileged `appuser`; no Docker socket mounts; `contents: read` workflow
  permissions; actions and images pinned (SHAs/digests above); demo credentials are
  labelled placeholders, overridable via git-ignored `.env`. TLS/external IdP remain
  pre-production prerequisites per DEPLOYMENT — not claimed.
- **Migration/rollback:** initial migration only enables the extension; downgrade
  drops it (documented as safe only on fresh dev databases). Rollback of the unit =
  `docker compose down -v` + revert created files/`uv.lock` dependency additions.
  Data-volume removal is explicit (`down -v`) in the documented cleanup.
- **Observability:** container healthchecks + `/health/ready` checks provide the M0
  signal; api logs visible via `docker compose logs`. No OTel wiring yet (M5.1).
- **Test adequacy:** unit tests prove readiness state transitions without infrastructure
  (via the `check_database` seam) and integration proves the real thing against
  PG18.7/pgvector 1.0.0 — SQLite-style substitutes were not used. The seam is thin and
  the integration test would catch a fake implementation.
- **Dependency/security risks:** (a) remote CI unproven until first push (BLOCKED
  above — the largest honesty gap in this unit); (b) PG18 volume-layout gotcha will
  bite anyone copying older compose examples — documented; (c) Redis 8 tri-license
  (M0.1 D-3) applies to the composed server — demo scope as decided, SBOM at release;
  (d) `httpx` TestClient deprecation warning persists (M1.2 decision).
- **Alternatives considered:** running migrations automatically on API boot (rejected:
  DEPLOYMENT requires explicit once-only command); separate migration service (rejected
  for M0.3 scale: `exec alembic` on the api service is the explicit command);
  publishing the workflow with floating action tags (rejected: T10/REFERENCES require
  SHA pinning); postgres `latest`/`pg16` images (rejected: M0.1 ratified PG18 +
  pgvector 1.0.0, digest-pinned here); adding a Redis password (rejected for loopback
  demo: broker holds no business truth per ADR-007; revisit before any shared host).
- **Unverified claims:** GitHub-hosted execution of both jobs; behaviour on Linux CI
  runners (local proof is Windows Docker Desktop running Linux containers — same
  images, different kernel/host path); restore/backup behaviour (M6); schema
  migrations beyond extension enablement (M1+).

## Owner review

- Proposed status (agent, before decision): **PASS pending owner acceptance**, with
  remote CI execution explicitly BLOCKED until the owner's commit/push direction.
- **Explicit owner decision: ACCEPTED, 2026-12-09.** M0.3 recorded **VERIFIED** in
  `planning/work-units.json` (evidence: this file; `owner_acceptance: 2026-12-09`).
  The owner additionally approved: per-work-unit issue/branch/PR workflow (recorded in
  CONTRIBUTING.md) and a **public MIT-licensed** GitHub repository named `retailops`
  with a retrospective initial import commit for M0.1–M0.3. Remote-CI closure is
  documented in the post-push addendum below.
- Milestone note: M0 exit additionally requires the owner's explicit **M0 GO** after
  M0.3 acceptance — not given yet and not assumed.
- Unresolved risks: PG18 volume-layout documentation (mitigated in-file); Redis license
  posture on any future redistribution (D-3 condition); httpx2 decision (M1.2);
  Windows-local vs Linux-CI differences until the first remote run completes (addendum).
- Next work unit: M1.1 — **not started**, pending the M0 GO decision and an explicit
  instruction to proceed under the per-work-unit workflow.

## Post-push addendum (2026-12-09, after owner acceptance)

- Initial import commit: `7193b1b22bac46fdccb37d6b5ee477f88408e256`
  ("M0.1-M0.3: ratified architecture, API bootstrap, Compose and CI foundation";
  retrospective import — per-work-unit workflow applies from M1.1 onward).
- GitHub repository: https://github.com/kefyusuf/retailops (public, MIT LICENSE at root,
  `.gitattributes` pins LF line endings).
- First remote CI run: https://github.com/kefyusuf/retailops/actions/runs/48269250250 —
  **conclusion: success**. Deterministic checks job passed in 12s (checkout, setup-uv,
  `uv sync --locked`, ruff check, ruff format --check, mypy strict, deterministic
  pytest); Database smoke job passed in 33s (pgvector service, `alembic upgrade head`,
  integration pytest). Watched with `gh run watch --exit-status` (exit 0).
  This closes the remote-CI BLOCKED gate recorded above.
- This addendum itself is committed immediately after the run above; its push triggers
  a second CI run whose result is visible at the repository's Actions tab.
