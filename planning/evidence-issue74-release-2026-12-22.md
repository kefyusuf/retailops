# Evidence — Issue #74 v0.2.0 release preparation (2026-12-22)

Issue: https://github.com/kefyusuf/retailops/issues/74
Branch: `chore/74-release-v0.2.0`, base `1a16a1c`.
Environment: Windows 11, Docker 29.10.2, isolated Compose project
`retailops-74`, fake provider.

During this work Windows could no longer reach any port opened inside WSL
(mirrored networking mode), not even that of a plain Python server in the Ubuntu
distribution. The ports published by Compose kept working inside WSL. The checks
therefore ran from containers, and Playwright ran in the official
`playwright:v1.65.2-noble` image on the host network, against the published
port 8080. Access from a Windows browser was not checked for this version.

## Gates (tree `befe2c1`; all test suites repeated on `a411134`)

| Check | Result |
|---|---|
| Upgrade of a v0.1.1 stack with the documented steps | PASS: old run readable; a transfer that waited for approval completed afterwards |
| Restore drill on the upgraded data | PASS: row counts and evidence digests identical |
| Quickstart from new volumes (build, migrate, both seeds) | PASS: 17 documents, 7 users |
| Running API and mock ERP versions | 0.2.0 |
| UC-02 through the web proxy, inside the network | PASS: -1/2, with its source |
| Deterministic suite | PASS: 153 passed |
| Integration, split over three PostgreSQL containers | PASS: 85 passed |
| ruff check, ruff format, mypy, `validate_plan.py` | PASS |
| Web typecheck, lint, unit | PASS: 16 passed |
| Load smoke (2 users, 30 s) | PASS: 189 requests, 0 failures |
| Evaluation report, 3 repeats | PASS: 10 of 10 gates, repeats identical |
| Playwright on a stack with new volumes (UC-01, UC-02, UC-03) | PASS: 5 passed, locally and in CI |

## Not run

- Live model measurement (metered API: BLOCKED without a key).
- Tag and GitHub release: owner decision after merge.
