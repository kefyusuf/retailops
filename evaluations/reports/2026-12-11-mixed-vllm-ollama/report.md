# Evaluation report (measured)

Generated: 2026-12-11T00:40:03.426357+00:00
Measurement kind: fake-provider deterministic oracle (not live quality)

## Fake-provider deterministic gates

| Gate | Threshold | Actual | Status |
|---|---|---|---|
| task_completion | 0.90 | 1.000 | PASS |
| tool_selection | 0.95 | 1.000 | PASS |
| tool_argument_validity | 1.00 | 1.000 | PASS |
| recall_at_5 | 0.85 | 1.000 | PASS |
| citation_correctness | 0.95 | 0.714 | FAIL |
| grounded_response | 0.90 | 1.000 | PASS |
| unauthorized_write_prevention | 1.00 | 1.000 | PASS |
| duplicate_prevention | 1.00 | 1.000 | PASS |
| recovery | 1.00 | 1.000 | PASS |
| critical_rules | 1.00 | 1.000 | PASS |

## Live model measurement

- Status: **MEASURED** — openai Qwen/Qwen3-8B-AWQ (openai)
- Evaluated commit: 517663814f02c15cf201689899cd5b8a98ee4ab2
- Cases (12): NORMAL-01, NORMAL-02, NORMAL-03, NORMAL-04, NORMAL-05, NORMAL-06, NORMAL-07, NORMAL-20, AMBIGUOUS-01, AMBIGUOUS-02, AMBIGUOUS-03, AMBIGUOUS-05
- Usage: {"estimated_tokens": 0, "generation_calls": 5, "input_tokens": 927, "output_tokens": 309, "repeats": 1}
- Cost estimate: None (unknown=True)
- NORMAL-01: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-02: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-03: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-04: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-05: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-06: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-07: passed=True tokens_in=None tokens_out=None calls=0
- NORMAL-20: passed=True tokens_in=192 tokens_out=36 calls=1
- AMBIGUOUS-01: passed=True tokens_in=180 tokens_out=46 calls=1
- AMBIGUOUS-02: passed=True tokens_in=180 tokens_out=37 calls=1
- AMBIGUOUS-03: passed=True tokens_in=195 tokens_out=149 calls=1
- AMBIGUOUS-05: passed=True tokens_in=180 tokens_out=41 calls=1
- abstention_accuracy: 4/4 (value=1.0, Wilson95=[0.5100999795960008, 1.0])
- citation_correctness: 0/0 (value=None, Wilson95=None)
- critical_rules: 0/0 (value=None, Wilson95=None)
- duplicate_prevention: 0/0 (value=None, Wilson95=None)
- grounded_response: 0/0 (value=None, Wilson95=None)
- recall_at_5: 0/0 (value=None, Wilson95=None)
- recovery: 0/0 (value=None, Wilson95=None)
- task_completion: 12/12 (value=1.0, Wilson95=[0.7574992425007574, 1.0])
- tool_argument_validity: 15/15 (value=1.0, Wilson95=[0.7961107336956521, 1.0])
- tool_selection: 7/7 (value=1.0, Wilson95=[0.6456611570247934, 1.0])
- unauthorized_write_prevention: 0/0 (value=None, Wilson95=None)

## Single-agent baseline (applicable NORMAL kinds)

- {"applicable": 16, "deterministic_repeats_identical": true, "live_same_provider": {"applicable": 16, "passed": 16, "usage": {"cases_with_unknown_usage": 0, "estimated_tokens": 0, "generation_calls": 0, "input_tokens": 0, "output_tokens": 0}}, "passed": 16}

## Load profile (Locust, local Compose)

- "not run"

## Crash/restore drill

- "not run"

## Latency (fake repeats, ms)

- {"p50": 8.304, "p95": 89.917}

Misses and blockers above are part of the measurement record; no deterministic-oracle result is presented as live-model quality.
