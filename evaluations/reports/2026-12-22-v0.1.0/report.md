# Evaluation report (measured)

Generated: 2026-12-21T21:50:24.992505+00:00
Measurement kind: fake-provider deterministic oracle (not live quality)

## Fake-provider deterministic gates

| Gate | Threshold | Actual | Status |
|---|---|---|---|
| task_completion | 0.90 | 1.000 | PASS |
| tool_selection | 0.95 | 1.000 | PASS |
| tool_argument_validity | 1.00 | 1.000 | PASS |
| recall_at_5 | 0.85 | 1.000 | PASS |
| citation_correctness | 0.95 | 1.000 | PASS |
| grounded_response | 0.90 | 1.000 | PASS |
| unauthorized_write_prevention | 1.00 | 1.000 | PASS |
| duplicate_prevention | 1.00 | 1.000 | PASS |
| recovery | 1.00 | 1.000 | PASS |
| critical_rules | 1.00 | 1.000 | PASS |

## Live model measurement

- Status: **BLOCKED** — live repeats require RETAILOPS_LLM_PROVIDER=ollama (local, keyless) or openai with RETAILOPS_OPENAI_API_KEY
- Evaluated commit: 0dc2c74ca37bf934bf29aa08ffed5579d16027a6
- Cost estimate: None (unknown=True)

## Single-agent baseline (applicable NORMAL kinds)

- {"applicable": 16, "deterministic_repeats_identical": true, "live_same_provider": null, "passed": 16}

## Load profile (Locust, local Compose)

- "not run"

## Crash/restore drill

- "not run"

## Latency (fake repeats, ms)

- {"p50": 15.993, "p95": 99.745}

Misses and blockers above are part of the measurement record; no deterministic-oracle result is presented as live-model quality.
