# Evidence — Issue #74 v0.2.0 release preparation (2026-12-22)

Issue: https://github.com/kefyusuf/retailops/issues/74
Branch: `chore/74-release-v0.2.0`, base `1a16a1c`.
Environment: Windows 11, Docker 29.10.2, isolated Compose project
`retailops-74`, fake provider.

Docker Desktop stopped forwarding published ports to Windows during this work,
also for a plain `python:3.13-slim` container. From then on the checks ran from
containers inside the Compose network, and Playwright was left to CI.

## Gates (tree `befe2c1`)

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
| Playwright (UC-01, UC-02, UC-03) | CI on the pull request; required before merge |

## Not run

- Playwright locally, for the reason above.
- Live model measurement (metered API: BLOCKED without a key).
- Tag and GitHub release: owner decision after merge.
