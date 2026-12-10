# Evidence — Issue #46 part 1: route-enum migration + model sweep (2026-12-10)

Issue: https://github.com/kefyusuf/retailops/issues/46 (part 1 of 2;
wave-3 engine shoot-out remains open).

## Migration (commit 7834261 + RED d439037)

- `AgentPlan.steps[]` → `route` enum (8 codes derived from the existing
  deterministic route table); `steps` is now a derived property.
- `validate_plan_routes` checks intent↔route consistency
  (`none` ⇔ clarify/unsupported); planner guidance restates route codes.
- FakeProvider heuristic, graph supervisor (`plan.steps` property),
  and all test constructions updated to route codes.
- Bench script config D now imports the production schema/guidance.

Gates: unit 129 passed, integration 66 passed, ruff clean, mypy clean.

## Bounded live verification (Ollama qwen3:8b via production /v1 path)

```bash
RETAILOPS_DATABASE_URL=<local pg> RETAILOPS_LLM_PROVIDER=ollama \
uv run python -m retailops.evaluations.report --repeats 1 --live-repeats 1 \
  --live-max-cases 12 --out-dir evaluations/reports/2026-12-10-routeenum
# deterministic_repeats_identical=True live=MEASURED @7834261
```

Result: task_completion 12/12, abstention 4/4, tool_selection 7/7,
tool_argument_validity 18/18; **exactly 1 generation call per planner
case (zero repairs)**. Fake oracle unchanged (citation 0.714 — #41).
Planner latency still 5–19 s because the /v1 path runs Qwen3 thinking
mode (`think`/`chat_template_kwargs` via /v1 measured as ignored);
the ~1 s native think-off path is wave-3 engine work.

## Model-size sweep below 9B (route-enum, native Ollama, think off)

`uv run python scripts/bench_local_inference.py --model qwen3:<size> --route-enum-only --repeats 3`
→ `evaluations/bench/2026-12-10-sweep-qwen3-*.json`

| Model | Schema | Consistent | Intent | Median |
|---|---:|---:|---:|---:|
| qwen3:8b (5.2 GB) | 1.00 | 0.92 | 0.75 | 1.11 s |
| qwen3:4b (2.5 GB) | 1.00 | 1.00 | 0.62 | 0.94 s |
| qwen3:1.7b (1.4 GB) | 1.00 | 0.96 | 0.50 | 0.49 s |
| qwen3:0.6b (0.5 GB) | 1.00 | 1.00 | 0.38 | 0.34 s |

Schema validity is size-independent; intent discrimination (clarify /
unsupported routing) is the capacity axis and degrades below 8B.
Production default stays qwen3:8b; 4B is the documented fallback.

Verdict: #46 part 1 PASS. Part 2 (wave-3 llama-server / LM Studio /
vLLM shoot-out incl. think-off production path) remains open on #46.
