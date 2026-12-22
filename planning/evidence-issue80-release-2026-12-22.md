# Evidence — Issue #80 v0.3.0 release preparation (2026-12-22)

Issue: https://github.com/kefyusuf/retailops/issues/80
Branch: `chore/80-release-v0.3.0`, on top of the #78 fix (PR #79).
Environment: Windows 11, Docker 29.10.2, isolated Compose project
`retailops-80`, fake provider. All checks ran from Windows.

## Gates (tree `ef91a34`)

| Check | Result |
|---|---|
| Upgrade of a v0.2.0 stack with the documented step | PASS: old run readable; a transfer that waited for approval completed afterwards |
| Restore drill on the upgraded data | PASS: row counts and evidence digests identical |
| Quickstart from new volumes (build, migrate, both seeds) | PASS: 17 documents, 7 users |
| Running API and mock ERP versions | 0.3.0 |
| Deterministic suite | PASS: 173 passed |
| Integration, split over three PostgreSQL containers | PASS: 85 passed |
| ruff check, ruff format, mypy, `validate_plan.py` | PASS |
| Web typecheck, lint, unit | PASS: 26 passed |
| Load smoke (2 users, 30 s) | PASS: 172 requests, 0 failures |
| Evaluation report, 3 repeats | PASS: 10 of 10 gates, repeats identical |
| Playwright on a stack with new volumes (UC-01, UC-02, UC-03) | PASS: 5 passed |

## DeepSeek (not repeated on this tree)

- The live planner test passed before PR #77 was merged:
  `planning/evidence-issue76-deepseek-2026-12-22.md`.
- After the merge the owner ran one inventory request on the local stack with
  the real API: COMPLETED in 3.7 s, one call to `api.deepseek.com`, no key in
  the container logs.

## Not run

- Live OpenAI and Ollama smoke tests; the code of both providers is unchanged
  since v0.2.0.
- Live model quality measurement.
- Tag and GitHub release: owner decision after merge.
