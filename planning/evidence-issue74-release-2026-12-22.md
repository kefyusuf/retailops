# Evidence — Issue #74 v0.2.0 release preparation (2026-12-22)

Issue: https://github.com/kefyusuf/retailops/issues/74
Branch: `chore/74-release-v0.2.0`, base `1a16a1c`.
Environment: Windows 11, Docker 29.10.2, isolated Compose project
`retailops-74`, fake provider.

For part of this work Windows could not reach any port opened inside WSL. The
cause was local: the endpoint security software on the machine was paused, and
access returned as soon as it was resumed. Until then the checks ran from
containers. Playwright first ran inside WSL and was then repeated from Windows.

Correction (issue #80): the security software was not the cause. WSL mirrored
networking corrupted the destination port of packets from Windows
(microsoft/WSL#41137). The security software probably only hid this.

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
| Playwright on a stack with new volumes (UC-01, UC-02, UC-03) | PASS: 5 passed, from Windows, inside WSL and in CI |

## Not run

- Live OpenAI smoke test (metered API: BLOCKED without a key). The live Ollama
  smoke test passed with `qwen3:8b`.
- Live model quality measurement.
- Tag and GitHub release: owner decision after merge.
