# Evidence — Issue #76 DeepSeek provider (2026-12-22)

Issue: https://github.com/kefyusuf/retailops/issues/76
Branch: `feat/76-deepseek-provider`, base `6fff08a`.
Environment: Windows 11, isolated Compose project `retailops-76`, new volumes.

| Check | Result |
|---|---|
| RED | the new test module failed at import: no DeepSeek provider |
| Deterministic suite | PASS: 173 passed, 20 of them new |
| Integration (real PostgreSQL) | PASS: 85 passed |
| ruff check, ruff format, mypy, `validate_plan.py` | PASS |
| Web unit; Playwright on the default stack | PASS: 16 passed; 5 passed |
| Worker with DeepSeek selected, stub server, valid key | PASS: run COMPLETED |
| Wrong key; missing key | PASS: run FAILED, no fallback |
| Key in container logs or database dump | none |
| Live DeepSeek API, `deepseek-flash`, 3 planner calls | PASS: 1293 input and 127 output tokens |

The first integration run failed on connection timeouts, because Windows could
not reach WSL ports. It passed unchanged from inside the Docker network.

The live test covers planning only: three intents, one run. A full worker run
against the real API, live quality, load smoke and restore drill were not run.
