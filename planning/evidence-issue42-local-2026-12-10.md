# Evidence — Issue #42 bounded LOCAL live evaluation (2026-12-10)

Issue: https://github.com/kefyusuf/retailops/issues/42 (reframed by owner
direction: local models are the project goal; no frontier/paid API).
Branch: `fix/local-ollama-provider`. Evaluated commit:
`e2370da6ab4d` (code); report artifacts generated at that commit.

## Environment (measured, not assumed)

| Item | Value |
|---|---|
| Ollama | 0.40.6, host loopback `127.0.0.1:11434` |
| Generation | `qwen3:8b` (Q4_K_M) via OpenAI-compatible `/v1/chat/completions` |
| Embeddings | `nomic-embed-text` (768d) |
| GPU | NVIDIA RTX 4060 Ti 16 GB |
| Data | synthetic fixtures only; credentials: none (local keyless) |
| Cost | 0.0 (local compute); metered-API price is not modeled |

## Findings during bring-up (all fixed/tested in this branch)

1. Ollama `/v1/responses` structured output did **not** enforce the plan
   schema (free-text steps). Adapter is chat-first with responses fallback.
2. SDK `chat.completions.parse` surfaces schema failures as pydantic
   `ValidationError`, bypassing the planner repair. Adapter now maps it to
   `ProviderOutputError` (unit-tested).
3. qwen3:8b repeatedly emitted duplicate steps; the single repair then
   burned out (pre-guidance live run: 8/12, abstention 1/4). Planner now
   sends the deterministic route table (derived from `_ALLOWED_ROUTES`)
   as system guidance. Post-guidance: all planner cases pass in 1 call.

## Commands (exit 0 unless noted)

```bash
ollama pull qwen3:8b && ollama pull nomic-embed-text
RETAILOPS_LLM_PROVIDER=ollama uv run pytest -m live tests/live/test_ollama_live.py -q   # 1 passed
RETAILOPS_DATABASE_URL=postgresql+psycopg://retailops:<local>@127.0.0.1:5432/retailops \
RETAILOPS_LLM_PROVIDER=ollama \
uv run python -m retailops.evaluations.report \
  --repeats 1 --live-repeats 1 --live-max-cases 12 \
  --out-dir evaluations/reports/2026-12-10-local
# deterministic_repeats_identical=True live=MEASURED
uv run pytest tests/unit -q        # 120 passed
uv run ruff check .                # clean
uv run mypy <touched packages>     # clean
```

## Measured results (report: evaluations/reports/2026-12-10-local/)

Fake-provider oracle (60 cases, 1 repeat; identical gates to RC):
9 PASS, `citation_correctness` 0.481 FAIL (tracked separately as #41).

Live local subset (12 cases: NORMAL-01..07, NORMAL-20, AMBIGUOUS-01/02/03/05;
planner-driven cases prioritized by `--live-max-cases`):

| Metric | Live | Baseline (same provider, 16 direct-tool cases) |
|---|---|---|
| task_completion | 12/12 | 16/16 passed |
| abstention_accuracy | 4/4 | n/a (no planner counterpart) |
| tool_selection | 7/7 | — |
| tool_argument_validity | 16/16 | — |
| generation calls | 5 (652 in / 2505 out tokens, 0 estimated) | 0 |
| planner latency | 4.8–18.8 s per plan (qwen3:8b reasoning) | 0 |
| cost | 0.0 | 0.0 |

## Interpretation (no over-claim)

- Parity on direct-tool cases; the multi-agent graph's planner-dependent
  cases pass with the local model **after** route guidance + repair mapping.
  This subset does **not** establish a multi-agent advantage over the
  single-agent baseline (different case applicability), and repeats=1.
- Remaining blockers: full 40-case live set not run; `citation_correctness`
  FAIL is a fake-oracle retrieval property tracked in #41 (the live subset
  contained no RAG cases); metered-API measurement stays BLOCKED/no-key.

Verdict for #42 acceptance: PASS for the bounded local scope above;
full-set/repeats remain explicit follow-ups, recorded in RELEASE.md.
