# Work unit evidence — M2.1 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M2.1 — Provider and structured plan (M2)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #7, branch `m2.1-provider-plan`, RED then GREEN commits, PR merge.
- Base commit: `612a129` (M1.3 merge). Final commits in git log/PR.
- Approved contracts: AGENT-CONTRACT (plan schema, routes, budgets, one repair),
  ADR-002 (LangGraph later), ADR-004 (provider ports).
- Scope: created `retailops/providers/{base,fake,openai_provider,factory}.py`,
  `retailops/application/{planning,budget}.py`; config provider fields;
  `openai` runtime dependency; tests `test_provider_fake.py`,
  `test_provider_openai_adapter.py`, `test_plan_validator.py`,
  `tests/live/test_openai_live.py` (opt-in). No graph/agent execution yet (M2.2).
- RED: three test files failed at collection (modules absent), exit 2.
- GREEN: 22 targeted tests passed; live-marked test skipped without a key
  (1 skipped); deterministic suite 72 passed.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_provider_fake.py tests/unit/test_plan_validator.py tests/unit/test_provider_openai_adapter.py -q` | 2 | collection errors (modules absent) | PASS (RED) | RED commit |
| Provider/plan unit tests | same command after implementation | 0 | 22 passed (fake determinism+embedding normalisation, OpenAI stub mapping incl. retryable rate-limit, factory key requirement, route table, budget caps, one-repair success/failure, budget-before-call) | PASS | `tests/unit/test_provider_*.py`, `test_plan_validator.py` |
| Live smoke (opt-in) | `uv run pytest -m live -q` (no key set) | 0 | 1 skipped — correctly not a pass | BLOCKED (no credential in env; opt-in by design) | `tests/live/test_openai_live.py` |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | 72 passed, 15 deselected | PASS | — |
| Types/lint/format | `uv run mypy apps/api/src`; `uv run ruff check .`; `uv run ruff format --check .` | 0 | strict clean (33 files), lint/format clean | PASS | — |
| Static plan | `python scripts/validate_plan.py` | 0 | PASS | PASS | — |

### Failed attempts preserved

1. Test helper `_plan` initially recursed into itself after a scripted rename —
   fixed to construct `AgentPlan` with the required summary field.
2. OpenAI `RateLimitError` stub used a hand-made namespace response; SDK 3.66
   requires a real `httpx.Response` — stub rebuilt accordingly (adapter code was correct).

## Self-review

- **Correctness:** plan routes are a deterministic allow-table (no model-chosen
  routes); repair is exactly once and only for invalid output/route, never for
  transport errors; budget is reserved before every generation call and consumed
  on failures, with conservative estimates when usage is unknown.
- **Boundary:** generation and embedding are separate ports (ADR-004); structured
  output is validated by each adapter against the caller's schema; fake provider
  is the CI default and its keyword fallback is labelled fake routing, never a
  model result.
- **Security:** no network in deterministic tests (stub client + MockTransport
  free); API key only via SecretStr env; live test skips without a key.
- **Alternatives:** `responses.parse` structured outputs over manual JSON mode
  (schema-enforced by provider); hand-mapped `output_parsed`/`parsed` both
  accepted for SDK shape tolerance.
- **Unverified claims:** real OpenAI behaviour (live smoke BLOCKED without a key
  in this environment — the M5.3 measured run is where live evidence is required);
  LangGraph consumption of plans (M2.2).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M2.1 VERIFIED at merge.
- Next: M2.2 (inventory/sales graph) under the same directive/workflow.
