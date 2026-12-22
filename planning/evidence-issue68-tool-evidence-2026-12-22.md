# Evidence — Issue #68 tool results as evidence (2026-12-22)

Issue: https://github.com/kefyusuf/retailops/issues/68
Branch: `feat/68-tool-evidence`, base `8ad27d4`.
Environment: Windows 11, isolated Compose project `retailops-68`, three
throwaway PostgreSQL containers for the integration suite, fake provider.

## RED

- 6 integration tests failed: references did not resolve, or records did not
  match the schema. The unit module failed on the missing import.
- The web component test for sources failed because no source was rendered.
- With storage in place, the 6 tests still failed on the `agent_finding` source
  type alone. The schema change is a separate commit for the owner's decision.

## Gates

| Check | Result |
|---|---|
| Deterministic suite | PASS: 153 passed |
| Integration (real PostgreSQL) | PASS: 77 passed |
| ruff check, ruff format, mypy, `validate_plan.py` | PASS |
| Web typecheck, lint, unit | PASS: 15 passed |
| Playwright on a stack with new volumes | PASS: 5 passed |
| Evaluation gates | PASS: 10 of 10 (report not committed) |
| Upgrade of a running v0.1.1 stack | PASS: old run readable; a transfer that waited for approval before the upgrade completed after it, and all its references resolved |

## Known limits

- Tool results of runs from before the upgrade cannot be recovered.
- Execution evidence is not stored as evidence records.
- A run that exceeds its budget inside an agent step keeps the error only.
- Not run: live model measurement, load smoke, restore drill.
