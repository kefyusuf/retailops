# Evidence — Issue #63 v0.1.0 release preparation (2026-12-22)

Issue: https://github.com/kefyusuf/retailops/issues/63
Branch: `chore/63-release-v0.1.0`, base `b6a0623`.
Environment: Windows 11, Docker 29.10.2, isolated Compose project
`retailops-v010` with new volumes, fake provider.

## Defect found and fixed

The Evaluations screen was empty in the Compose demo: the API image did not
contain `evaluations/reports`. The loader also chose reports by directory name,
which would have shown an older report with a failing citation gate.

- RED (`8f70c83`): 3 unit tests and 1 Playwright test failed for these reasons.
- GREEN (`0dc2c74`): the image copies the reports; `generated_at` decides which
  report is the latest; unreadable reports are skipped.

## Gates

| Check | Tree | Result |
|---|---|---|
| Quickstart from new volumes (build, migrate, both seeds) | `f45029d` | PASS: 17 documents, 7 users |
| Deterministic suite | `f45029d` | PASS: 142 passed |
| ruff check, ruff format, mypy, `validate_plan.py` | `f45029d` | PASS |
| Web typecheck and lint | `f45029d` | PASS |
| Web unit | `b6a0623` | PASS: 5 passed (web sources unchanged since) |
| Integration on a separate PostgreSQL | `b6a0623` | PASS: 68 passed; CI repeats it on the PR head |
| Playwright on the clean stack | `f45029d` | PASS: 4 passed |
| UC-01, UC-02 through the web proxy | `0dc2c74` | PASS: both COMPLETED |
| UC-03 effect in the mock ERP | `f45029d` | PASS: one OPEN request of 26 units; source stock still 100 |
| Trace joins API and worker | `f45029d` | PASS: `4e0c85bebfdff29de813a55dbef509c4`, 2 instances |
| Evaluation report, 3 repeats | `0dc2c74` | PASS: 10 of 10 gates, repeats identical |

One earlier Playwright run had 1 failure (the SSE test). A manual check had just
used the same analyst sign-in allowance (5 per minute), which is the likely
cause. The later run on new volumes passed 4 of 4.

## Not run

- Live model measurement (metered API: BLOCKED without a key).
- Load smoke and restore drill (last run 2026-12-09).
- Tag and GitHub release: owner decision after merge.
