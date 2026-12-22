# Evidence — Issue #66 run event stream (2026-12-22)

Issue: https://github.com/kefyusuf/retailops/issues/66
Branch: `fix/66-event-stream`, base `ca2e940`.
Environment: Windows 11, isolated Compose project `retailops-66` with new
volumes, three throwaway PostgreSQL containers, fake provider.

## RED

- Reproduced: the stream of a `REJECTED` or `CANCELLED` run kept polling.
- `Last-Event-ID` was ignored, and a deactivated user kept receiving events.
- The web client reconnected after the server had closed the stream normally.
- An open stream held one database connection (measured: 1, now 0).

## Gates

| Check | Result |
|---|---|
| Deterministic suite | PASS: 153 passed |
| Integration (real PostgreSQL) | PASS: 85 passed, 8 of them new |
| ruff check, ruff format, mypy, `validate_plan.py` | PASS |
| Web typecheck, lint, unit | PASS: 16 passed |
| Playwright on a stack with new volumes | PASS: 5 passed |
| Cancel with an open stream through the web proxy | PASS: STREAM_END received, connection closed within a second |

## Known limits

- After access is lost, events can still arrive for up to 5 seconds.
- The status is now read before the events, so that a final event committed in
  between is not lost. This ordering has no test of its own.
- Not run: live model measurement, load smoke, restore drill.
