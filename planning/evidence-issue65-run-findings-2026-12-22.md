# Evidence — Issue #65 run findings and evidence (2026-12-22)

Issue: https://github.com/kefyusuf/retailops/issues/65
Branch: `feat/65-run-findings`, stacked on PR #67 (`32bdab2`).
Environment: Windows 11, isolated Compose project `retailops-65` with new
volumes, separate throwaway PostgreSQL for the integration suite, fake provider.

## RED

- API: 3 integration tests failed because `GET /runs/{id}` returned no findings
  and `/evidence` did not exist; the unit module failed on the missing import.
- Web: the component test failed on the missing component. The Playwright test
  was written before the screen but was not run against the old screen.

## Gates (application code at `820b585`)

| Check | Result |
|---|---|
| Deterministic suite | PASS: 147 passed |
| Integration (real PostgreSQL) | PASS: 71 passed |
| ruff check, ruff format, mypy, `validate_plan.py` | PASS |
| Web typecheck, lint, unit | PASS: 13 passed |
| Playwright on the new stack | PASS: 5 passed |
| Approved transfer run | PASS: evidence holds two passes (8 records); the screen shows 4 findings |

## Known limits

- Tool results are not stored as evidence and the stored records do not match
  `contracts/schemas/evidence.schema.json` (#68).
- Not run: live model measurement, load smoke, restore drill.
