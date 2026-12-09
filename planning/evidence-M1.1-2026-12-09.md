# Work unit evidence — M1.1 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M1.1 — Retail domain and deterministic fixtures (M1)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09** ("continue until the documents are fully implemented, to sector
  standards") — recorded here as the M0 GO + continue authority for M1 units.
  Per-work-unit issue/branch/PR workflow (owner-approved 2026-12-09) applies:
  issue #1, branch `m1.1-retail-domain`, RED commit then GREEN commit.
- Base commit, tested tree, final commit: base `8255e73` (M0.3 evidence commit);
  tested tree = branch head at PR time (see git log); final commit recorded in PR.
- Approved contracts/ADR versions: PRD business rules, DATA-MODEL (ERP tables),
  TEST-STRATEGY, ADR-001…009 as ratified in M0.1.
- Scope and changed paths: created `retailops/domain/{models,calculations,fixtures}.py`,
  `retailops/infrastructure/erp_models.py`; tests
  `tests/unit/test_domain_{calculations,fixtures}.py`,
  `tests/integration/test_erp_models.py`; this file. No API/ERP endpoints yet (M1.2),
  no tools (M1.3).
- RED test or documented precondition, expected failure and actual output:
  `uv run pytest tests/unit/test_domain_calculations.py tests/unit/test_domain_fixtures.py -q`
  before implementation → exit 2, `ModuleNotFoundError: No module named 'retailops.domain'`.
- GREEN targeted results: domain unit tests **17 passed**; ERP integration test
  **1 passed** against real PostgreSQL 18.7 (fixture insert of 112 sales rows into a
  disposable schema, PK/CHECK/partial-unique-index constraint probes via savepoints).
- Regression, integration, security and other required gates: deterministic suite +
  ruff/mypy/format/validator below; integration proof is real-DB (no SQLite substitute).

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_domain_calculations.py tests/unit/test_domain_fixtures.py -q` | 2 | collection errors, domain module absent | PASS (RED demonstrated) | branch RED commit |
| Domain unit tests | same command after implementation | 0 | 17 passed (coverage incl. zero-sales/missing/threshold-boundary, decline ±20%, transfer golden 26 / cap 50 / cross-region / missing evidence / same-store, integer-money rejection, fixture goldens −50% and 0.5d coverage) | PASS | `tests/unit/test_domain_*.py` |
| ERP schema integration | `TEST_DATABASE_URL=postgresql://retailops:<demo>@127.0.0.1:5432/retailops uv run pytest tests/integration/test_erp_models.py -q` (compose postgres up) | 0 | 1 passed | PASS | `tests/integration/test_erp_models.py` |
| Types | `uv run mypy apps/api/src` | 0 | Success, 11 source files (strict) | PASS | `pyproject.toml` |
| Lint+format | `uv run ruff check .` / `uv run ruff format --check .` | 0 | clean | PASS | — |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | all unit tests pass (see run output) | PASS | — |
| Static plan | `python scripts/validate_plan.py` | 0 | PASS | PASS | `scripts/validate_plan.py` |

### Failed attempts preserved

1. `CheckConstraint`/`UniqueConstraint` mistakenly passed as column arguments in
   `erp_models.py` → SQLAlchemy collection AssertionError at import; corrected to
   table arguments / `unique=True` (import smoke added to the workflow).
2. Integration test initially mixed `Connection`/`Session` APIs (`add_all` on a
   connection, `create_all` on a session) → rewritten to a Session scoped by the
   connection `search_path` option against a disposable schema; green afterwards.

## Self-review

- **Correctness:** golden examples from fixtures/README.md reproduce exactly
  (IST-001 −50%, coverage 1/2 day; transfer 26, excess 72, reserve 28). Money is
  integer minor units end-to-end; float/bool inputs rejected. `Fraction` arithmetic
  avoids float drift in coverage/relative change. Missing sales days surface as
  `insufficient_evidence`/missing_dates, never as zeroes (DATA-MODEL invariant).
- **Boundary:** domain package has zero framework imports (verified by import graph:
  only stdlib). ERP ORM lives in infrastructure; Alembic app-DB tables start in M1.2
  (ERP fixture schema is owned/created by the mock ERP service, matching DATA-MODEL
  ownership; rationale recorded here rather than silently creating ERP tables in the
  app migration chain).
- **Idiomatic usage:** frozen/slotted dataclasses with `__post_init__` invariants;
  SQLAlchemy 2 `Mapped` declarative models with database-level CHECK/PK/partial
  unique index; deterministic sorted fixture loading with duplicate-key rejection.
- **Error paths:** invalid fixture shapes raise ValueError/TypeError at load;
  constraint violations surface as `IntegrityError` from PostgreSQL (probed in tests).
- **Migration/rollback:** no app-DB migration in this unit (0001 unchanged, still
  green); rollback = revert branch commits. ERP schema in tests is disposable.
- **Alternatives:** Decimal vs Fraction for coverage (Fraction chosen: exact for
  ratios of ints, no quantisation policy needed yet — presentation formatting is an
  API-layer concern in M1.2); Pydantic domain models vs dataclasses (dataclasses
  chosen: pure domain, no validation-framework coupling; Pydantic remains at API/DTO
  boundaries).
- **Unverified claims:** DB-backed fixture seeding through the ERP service (M1.2);
  window completeness against live queries (M1.3 tool adapters consume
  `select_window` semantics over ERP rows).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; recorded VERIFIED in
  `planning/work-units.json` at PR merge. This acceptance is the M0 GO for M1 recorded
  by the same directive.
- Next work unit: M1.2 under the same standing directive (issue/branch/PR per unit).
