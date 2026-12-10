# Evaluation report (measured)

Generated: 2026-12-10T11:03:35.196661+00:00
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

- Status: **MEASURED** — ollama qwen3:8b (local Ollama (keyless, synthetic data only))
- Evaluated commit: e2370da6ab4de15132d10fe34e81a2c85c45d14b
- Cases (12): NORMAL-01, NORMAL-02, NORMAL-03, NORMAL-04, NORMAL-05, NORMAL-06, NORMAL-07, NORMAL-20, AMBIGUOUS-01, AMBIGUOUS-02, AMBIGUOUS-03, AMBIGUOUS-05
- Usage: {"estimated_tokens": 0, "generation_calls": 5, "input_tokens": 652, "output_tokens": 2505, "repeats": 1}
- Cost estimate: 0.0 (unknown=False)
- NORMAL-01: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-02: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-03: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-04: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-05: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-06: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-07: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-20: passed=True tokens_in=137 tokens_out=677 calls=1
- AMBIGUOUS-01: passed=True tokens_in=125 tokens_out=214 calls=1
- AMBIGUOUS-02: passed=True tokens_in=125 tokens_out=861 calls=1
- AMBIGUOUS-03: passed=True tokens_in=140 tokens_out=451 calls=1
- AMBIGUOUS-05: passed=True tokens_in=125 tokens_out=302 calls=1
- abstention_accuracy: 4/4 (value=1.0, Wilson95=[0.5100999795960008, 1.0])
- citation_correctness: 0/0 (value=None, Wilson95=None)
- critical_rules: 0/0 (value=None, Wilson95=None)
- duplicate_prevention: 0/0 (value=None, Wilson95=None)
- grounded_response: 0/0 (value=None, Wilson95=None)
- recall_at_5: 0/0 (value=None, Wilson95=None)
- recovery: 0/0 (value=None, Wilson95=None)
- task_completion: 12/12 (value=1.0, Wilson95=[0.7574992425007574, 1.0])
- tool_argument_validity: 16/16 (value=1.0, Wilson95=[0.8063865817272802, 1.0])
- tool_selection: 7/7 (value=1.0, Wilson95=[0.6456611570247934, 1.0])
- unauthorized_write_prevention: 0/0 (value=None, Wilson95=None)

## Single-agent baseline (applicable NORMAL kinds)

- {"applicable": 16, "deterministic_repeats_identical": true, "live_same_provider": {"applicable": 16, "passed": 16, "usage": {"cases_with_unknown_usage": 0, "estimated_tokens": 0, "generation_calls": 0, "input_tokens": 0, "output_tokens": 0}}, "passed": 16}

## Load profile (Locust, local Compose)

- "not run"

## Crash/restore drill

- "not run"

## Latency (fake repeats, ms)

- {"p50": 12.319, "p95": 74.859}

Misses and blockers above are part of the measurement record; no deterministic-oracle result is presented as live-model quality.
