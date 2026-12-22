# Evidence — Issue #70 v0.1.1 release preparation (2026-12-22)

Issue: https://github.com/kefyusuf/retailops/issues/70
Branch: `chore/70-release-v0.1.1`, base `72ee28a`.
Environment: Windows 11, isolated Compose project `retailops-70` with new
volumes and the telemetry profile, fake provider.

## Gates (tree `b4d4527`)

| Check | Result |
|---|---|
| Version test | Failed with only `pyproject.toml` bumped; passes with all components at 0.1.1 |
| Quickstart from new volumes (build, migrate, both seeds) | PASS: 17 documents, 7 users |
| Running API and mock ERP versions | 0.1.1; `/runs/{run_id}/evidence` is served |
| Deterministic suite | PASS: 148 passed |
| Integration, split over three separate PostgreSQL containers | PASS: 71 passed |
| ruff check, ruff format, mypy, `validate_plan.py` | PASS |
| Web typecheck, lint, unit | PASS: 13 passed |
| Playwright on the clean stack (UC-01, UC-02, UC-03) | PASS: 5 passed |
| UC-03 effect in the mock ERP | PASS: one OPEN request of 26 units; source stock still 100 |
| Trace joins API and worker | PASS: `141311a4d9f7008cb89e6e7442dc7053`, 2 instances, service version 0.1.1 |
| Evaluation report, 3 repeats | PASS: 10 of 10 gates, repeats identical |

## Not run

- Live model measurement (metered API: BLOCKED without a key).
- Load smoke and restore drill (last run 2026-12-09; the report repeats those figures).
- Tag and GitHub release: owner decision after merge.
