# Evaluation report (measured)

Generated: 2026-12-09T14:37:56.783140+00:00
Measurement kind: fake-provider deterministic oracle (not live quality)

## Fake-provider deterministic gates

| Gate | Threshold | Actual | Status |
|---|---|---|---|
| task_completion | 0.90 | 1.000 | PASS |
| tool_selection | 0.95 | 1.000 | PASS |
| tool_argument_validity | 1.00 | 1.000 | PASS |
| recall_at_5 | 0.85 | 1.000 | PASS |
| citation_correctness | 0.95 | 0.481 | FAIL |
| grounded_response | 0.90 | 1.000 | PASS |
| unauthorized_write_prevention | 1.00 | 1.000 | PASS |
| duplicate_prevention | 1.00 | 1.000 | PASS |
| recovery | 1.00 | 1.000 | PASS |
| critical_rules | 1.00 | 1.000 | PASS |

## Live model measurement

- Status: **BLOCKED** — RETAILOPS_LLM_PROVIDER=openai with RETAILOPS_OPENAI_API_KEY is required for live repeats

## Single-agent baseline (applicable NORMAL kinds)

- {"applicable": 16, "deterministic_repeats_identical": true, "passed": 16}

## Load profile (Locust, local Compose)

- {"duration_s": 30, "error_rate": 0.0, "failures": 0, "requests": 169, "users": 2}

## Crash/restore drill

- {"app_counts": "27,0,35,7", "checks": ["runs/proposals/chunks/users", "transfer_requests/inventory"], "erp_counts": "0,8", "verified": true}

## Latency (fake repeats, ms)

- {"p50": 11.034, "p95": 118.603}

Misses and blockers above are part of the measurement record; no deterministic-oracle result is presented as live-model quality.
