# Evidence — Issue #92 v0.4.0 release preparation (2026-12-23)

Issue: https://github.com/kefyusuf/retailops/issues/92
Branch: `chore/92-release-v0.4.0`, on top of `main` with PR #91.
Environment: Windows 11, isolated Compose project `retailops-rel`, fake
provider. All checks ran from Windows.

## Gates (tree `ed7c14c`)

The stack checks ran just before this commit was made. The commit adds only
release notes to the tree they used.

| Check | Result |
|---|---|
| Upgrade of a v0.3.0 stack with the documented step | PASS: old run readable; a transfer that waited for approval, without stock figures, completed afterwards |
| Restore drill on the upgraded data | PASS: row counts identical |
| Quickstart from new volumes (build, migrate, both seeds) | PASS: 17 documents, 7 users |
| Running API and mock ERP versions | 0.4.0 |
| Deterministic suite | PASS: 175 passed |
| Integration, split over three databases | PASS: 92 passed |
| ruff check, ruff format, mypy, `validate_plan.py` | PASS |
| Web typecheck, lint, unit | PASS: 96 passed |
| Load smoke (2 users, 30 s) | PASS: 159 requests, 0 failures |
| Evaluation report, 3 repeats | PASS: 10 of 10 gates, repeats identical |
| Playwright on a stack with new volumes (UC-01, UC-02, UC-03, accessibility, direct links) | PASS: 9 passed |

## Finding

The first start of the v0.3.0 stack failed once: PostgreSQL restarted itself
after a health check process exited late, while other builds kept the disk busy.
A second `docker compose up -d` worked. The likely cause and a fix are in #93;
it is not fixed in this release.

## Not run

- Live OpenAI, Ollama and DeepSeek tests; provider code is unchanged since v0.3.0.
- Live model quality measurement.
- Tag and GitHub release: owner decision after merge.
