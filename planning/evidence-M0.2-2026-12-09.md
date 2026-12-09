# Work unit evidence — M0.2 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M0.2 — Bootstrap API and quality toolchain (M0 Foundation)
- Owner / acceptance decision: **Owner accepted 2026-12-09** (see Owner review below);
  M0.2 recorded as VERIFIED in `planning/work-units.json` on that decision.
- Base commit, tested tree, final commit: no commit exists. Local git repository
  (`retailops`, initialised in M0.1) has an unborn `main` branch; all files untracked.
  Owner deferred LICENSE/visibility and any first commit in M0.1 (D-4), so commit/tree
  gates remain BLOCKED and no AI attribution applies. Status: `git log` →
  `fatal: your current branch 'main' does not have any commits yet`.
- Approved contracts/ADR versions: M0.1-ratified baseline (2026-12-09) — PRD,
  ARCHITECTURE (target layout `apps/api/src/retailops/...`), API-CONTRACT health paths,
  TEST-STRATEGY target commands, ADR-001…009 ACCEPTED (conditional).
- Scope and changed paths:
  - Created: `pyproject.toml`, `uv.lock`, `.python-version`, `.env.example`;
    `apps/api/src/retailops/__init__.py`, `config.py`, `api/__init__.py`, `api/app.py`,
    `api/health.py`; `tests/unit/test_health.py`, `tests/unit/test_config.py`;
    this evidence file.
  - Modified: `CONTRIBUTING.md` (local development + exact quality commands);
    `scripts/validate_plan.py` (mechanical ruff format; repository-file scan now excludes
    generated `.venv`/`.git`/cache directories and reads UTF-8 explicitly — required for
    the validator to run at all once `.venv` exists; all original assertions preserved).
  - Explicitly not created (later milestones): database layer, auth, domain services,
    tools, agents, RAG, migrations, Compose, CI workflows, frontend.
- RED test or documented precondition, expected failure and actual output: tests were
  written before any `retailops` code existed (after toolchain lock/sync only).
  `uv run pytest tests/unit -q` → exit **2**, collection errors
  `ModuleNotFoundError: No module named 'retailops'` in both test modules — failure for
  the intended reason (health endpoint/config absent), not pytest setup failure.
- GREEN targeted results: `uv run pytest tests/unit -q` → **11 passed** (3 health +
  8 config), exit 0. Live uvicorn smoke: `/health/live` 200 `{"status":"ok"}`,
  `/health/ready` 200 `{"status":"ready","checks":{"config":"ok"}}`.
- Regression, integration, security and other required gates: deterministic gate suite
  below (clean `uv sync --locked` from a deleted `.venv`, ruff check + format check,
  strict mypy, marker-filtered pytest, static plan validator). Integration/e2e/live
  gates: **N/A/BLOCKED by design** — no services or provider exist until M0.3/M2/M5.
  Evidence here is real local execution (not fake/mock/live model evidence; no model
  was called).

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED: health/config absent | `uv run pytest tests/unit -q` (before package code) | 2 | 2 collection errors, `ModuleNotFoundError: retailops` | PASS (RED demonstrated) | terminal output; tests in `tests/unit/` |
| GREEN targeted: health + config tests | `uv run pytest tests/unit -q` | 0 | 11 passed, 1 warning (Starlette `httpx` TestClient deprecation, see Risks) | PASS | `tests/unit/test_health.py`, `tests/unit/test_config.py` |
| Clean bootstrap | `rm -rf .venv && uv sync --locked` | 0 | Fresh environment built from lock only (Python 3.13.15, 32 packages); editable project import works from clean state | PASS | `uv.lock`, `pyproject.toml` |
| Locked versions (from lock) | `grep` on `uv.lock` / sync output | 0 | fastapi 0.166.0, pydantic 2.14.4, pydantic-settings 2.16.4, uvicorn 0.56.0, starlette 1.10.0; dev: pytest 9.2.0, ruff 0.17.6, mypy 2.4.1, httpx 0.29.0 | PASS | `uv.lock` |
| Lint | `uv run ruff check .` | 0 | `All checks passed!` (initial run exit 1, 9 errors — see Failed attempts) | PASS | `pyproject.toml` `[tool.ruff]` |
| Format check | `uv run ruff format --check .` | 0 | 75 files already formatted | PASS | `pyproject.toml` |
| Types (strict) | `uv run mypy apps/api/src` | 0 | `Success: no issues found in 5 source files` | PASS | `apps/api/src/retailops/` |
| Deterministic suite (TEST-STRATEGY command) | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | 11 passed, 1 warning | PASS | `pyproject.toml` markers |
| Static plan regression | `python scripts/validate_plan.py` | 0 | PASS (21 work units; at implementation M0.2 pending acceptance; re-run after owner acceptance 2026-12-09 PASS with M0.1+M0.2 VERIFIED) | PASS | `scripts/validate_plan.py` |
| Live server smoke (TestClient insufficient alone) | `uv run python` subprocess script spawning `uvicorn ...create_app --factory` on 127.0.0.1:8765, GET both health routes, terminate | 0 | LIVE 200 `{"status":"ok"}`; READY 200 checks config ok; startup log clean | PASS | terminal output recorded in chat/evidence |
| Commit/tree identity | `git log --oneline` | 128 | `your current branch 'main' does not have any commits yet` — first commit deferred by owner (M0.1 D-4) | BLOCKED (by owner deferral) | `planning/evidence-M0.1-2026-12-09.md` D-4 |
| Integration (Postgres/Redis/checkpoint) | — | — | No services in M0.2 scope (M0.3/M1+) | BLOCKED/N/A by design | ROADMAP M0.3 |
| Live-model evaluation | — | — | Opt-in from M2/M5; no provider in scope | N/A | PRD FR-07 |

### Failed attempts preserved (all rerun to green, none hidden)

1. First `uv sync` ran before the package existed, installing an empty project build;
   imports then failed (exit 2). Fixed by clean reinstall/re-sync; the final
   deleted-`.venv` clean sync (above) proves a from-scratch bootstrap works.
2. First `uv run ruff check .` → exit 1, 9 errors: import sorting in new tests and
   pre-existing `E501`/import-order findings in `scripts/validate_plan.py`. Import
   sorting auto-fixed; `E501` was removed from the selected rule set deliberately
   (the formatter owns line length; the baseline validator contains a necessarily long
   PASS string) — the formatter then reformatted the validator mechanically.
3. After `.venv` existed, `python scripts/validate_plan.py` → exit 1
   `UnicodeDecodeError` (cp1252) while scanning generated `.venv` JSON. Fixed by
   excluding generated directories (`.venv`, `.git`, caches) from the scan and reading
   repository files as explicit UTF-8; validator back to PASS with all original
   assertions intact.

## Self-review

- **Correctness:** `/health/live` returns exactly `{"status":"ok"}` with no other
  fields (no sensitive info); `/health/ready` checks only `config` — it does **not**
  claim database readiness that does not exist yet. Config defaults are loopback/local
  demo values; invalid environment/port/log-level/host and non-integer env port are
  all rejected by pydantic-settings validation (5 parametrized cases + env-var case).
- **Boundary and scope:** only M0.2 deliverables. One runtime dependency set
  (fastapi, pydantic-settings, uvicorn) plus dev tools (pytest, ruff, mypy, httpx for
  TestClient); no SQLAlchemy/LangGraph/Celery/pgvector yet — those belong to later
  units and were not pre-installed. No empty future modules were created.
- **Idiomatic usage:** FastAPI app factory + lifespan (no deprecated `on_event`),
  router-per-area, typed response models, `pydantic-settings` `BaseSettings` with
  `RETAILOPS_` prefix (the framework-native settings pattern), uv `dependency-groups`,
  hatchling wheel limited to the real package path, strict mypy.
- **Error paths:** invalid settings fail at `create_app()`/`Settings()` construction
  before serving; unknown routes 404 via framework defaults. `/health/ready` cannot
  be reached with invalid config because the app object does not exist.
- **Auth:** no authenticated endpoints exist yet; health routes expose no data.
  Server binds loopback by default in the documented command.
- **Migration/rollback:** no schema, no data. Rollback = delete created files (and
  `.venv`); `pyproject.toml`/`uv.lock` removal restores the planning-only tree.
- **Observability:** not implemented in M0.2 beyond `log_level` config; no logging of
  prompts/secrets occurs because no such data flows through health endpoints. OTel
  wiring belongs to M5.1 (dependency already present transitively via FastAPI lock,
  deliberately unused for now).
- **Test adequacy:** 11 focused tests cover both endpoints, the 404 fallthrough,
  defaults, env-var loading and 6 invalid-config shapes. No coverage percentage is
  claimed. The uvicorn subprocess smoke additionally proves the documented run command.
- **Dependency/security risks:** (a) Starlette 1.10 deprecates `httpx` for its
  TestClient in favour of `httpx2` — tests pass with one warning; decision deferred to
  the first unit needing a real HTTP client (M1.2 mock ERP), where `httpx` vs `httpx2`
  must be chosen explicitly and the warning re-checked. (b) fastapi 0.166.0 is a
  same-week release (M0.1 R-01): currently proven only for the health/factory surface
  by this unit's tests; M1 expands that proof. (c) `uv.lock` is the reproducibility
  source — CI must use `--locked` (documented in CONTRIBUTING).
- **Alternatives considered:** manual `os.environ` parsing instead of pydantic-settings
  (rejected: reinventing the framework-native, typed loader); module-level `app` +
  `on_event` (rejected: deprecated lifecycle, import-time config side effects; factory
  mode chosen); standard `src/retailops` layout (rejected: ARCHITECTURE target is
  `apps/api/src/retailops`); `E501` enforcement (rejected, see Failed attempts);
  pre-installing the full M1+ stack (rejected: scope discipline, unproven pins).
- **Unverified claims:** behaviour under PostgreSQL/Redis/checkpoint (M0.3+), auth and
  every non-health endpoint, Linux CI execution (local evidence is Windows + uv-managed
  CPython 3.13.15; CI truth is M0.3), Python 3.13.17 patch equivalence (`uv` fetched
  3.13.15 locally; lock is interpreter-patch agnostic within 3.13).

## Owner review

- Proposed status (agent, before decision): **PASS pending owner acceptance** — all
  M0.2 acceptance-gate items (health/config tests green, clean `uv sync --locked`,
  exact quality commands documented in CONTRIBUTING.md) evidenced above.
- **Explicit owner decision: ACCEPTED, 2026-12-09.** Resulting status: **M0.2 VERIFIED**
  in `planning/work-units.json` (evidence: this file; `owner_acceptance: 2026-12-09`).
  The validator's ledger assertion was generalised from the M0.1-only special case to
  the rule "VERIFIED only with acceptance recorded and evidence files present"
  (all other assertions unchanged; validator re-run PASS after the change).
- Unresolved risks carried forward: Starlette/httpx2 deprecation (choose in M1.2);
  same-week FastAPI pin proven only on the bootstrap surface (widens in M1); no
  commit/LICENSE yet (owner-deferred, M0.1 D-4); Linux CI proof pending M0.3.
- Next work unit: M0.3 — **not started**. Acceptance of M0.2 is not a GO for M0.3;
  the next unit starts only on an explicit owner instruction.
