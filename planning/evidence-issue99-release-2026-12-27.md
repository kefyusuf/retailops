# Evidence — Issue #99 v0.4.1 release preparation (2026-12-27)

Issue: https://github.com/kefyusuf/retailops/issues/99
Branch: `chore/99-release-v0.4.1`, on top of `main` with PR #98.
Environment: Windows 11, isolated Compose project `retailops-rel`, fake
provider.

The application code differs from v0.4.0 only in the version number. The release
carries two Compose settings: `init: true` for PostgreSQL (#93) and a restart
policy for the web UI (#98).

## Gates (tree `b91f6e4`)

| Check | Result |
|---|---|
| Upgrade of a v0.4.0 stack with the documented step | PASS: row counts of all 26 tables identical; old run readable; a transfer that waited for approval was approved and verified afterwards |
| Running API and mock ERP versions | 0.4.1 |
| New settings on the upgraded containers | PostgreSQL `init=true`; web `unless-stopped` |
| Deterministic suite | PASS: 177 passed |
| ruff check, ruff format, mypy, `validate_plan.py` | PASS |
| Web typecheck, lint, unit | PASS: 96 passed |
| Integration tests and Playwright on a stack with new volumes | Run by CI on the pull request, not locally |

The reproduction of the PostgreSQL restart, before and after the fix, is in PR #97.

## Not run

- Evaluation report, load smoke and restore drill: the v0.4.0 results stand,
  because the application code is unchanged.
- Live OpenAI, Ollama and DeepSeek tests.
- Tag and GitHub release: owner decision after merge.
