# Evidence — Issue #49 split generation/embedding composition (2026-12-11)

Issue: https://github.com/kefyusuf/retailops/issues/49
Branch: `feat/split-provider-composition`.

## Change

- `Settings.embedding_provider` (fake|openai|ollama, default None =
  follow `llm_provider`); `get_embedding_provider()` in the factory
  shares the same builder as `get_provider()`.
- `default_profile()` keys off the embedding provider.
- Wiring: documents API ingestion, rag seed, Celery retriever, and the
  evaluation report (ingestion + vector retrieval) now use the
  embedding provider; planner/executor surfaces keep the generation
  provider. Single-provider setups are behavior-identical.

## Gates

```bash
uv run pytest tests/unit -q          # 134 passed (3 new split-composition tests, RED first)
TEST_DATABASE_URL=<local pg> uv run pytest -m integration -q   # 67 passed
uv run ruff check . / format --check touched files / mypy apps/api/src   # clean
```

## Mixed live verification (vLLM generation + Ollama embeddings)

```bash
docker run -d --gpus all -p 8002:8000 -v wave3-hf-cache:/root/.cache/huggingface \
  -e VLLM_NO_USAGE_STATS=1 vllm/vllm-openai:v0.33.0 \
  --model Qwen/Qwen3-8B-AWQ --max-model-len 8192 --gpu-memory-utilization 0.80

RETAILOPS_DATABASE_URL=<local pg> \
RETAILOPS_LLM_PROVIDER=openai RETAILOPS_OPENAI_BASE_URL=http://127.0.0.1:8002/v1 \
RETAILOPS_OPENAI_API_KEY=dummy-local-mixed RETAILOPS_LLM_MODEL=Qwen/Qwen3-8B-AWQ \
RETAILOPS_EMBEDDING_PROVIDER=ollama \
uv run python -m retailops.evaluations.report --repeats 1 --live-repeats 1 \
  --live-max-cases 12 --out-dir evaluations/reports/2026-12-11-mixed-vllm-ollama
# deterministic_repeats_identical=True live=MEASURED @5176638
```

Result: task_completion 12/12, abstention 4/4, tool_selection 7/7,
tool_argument_validity 18/18; 5 generation calls (927 in / 309 out
tokens, zero estimated); planner-case latencies 0.73–2.88 s (vs
5–19 s on the single-provider Ollama thinking path); same-provider
baseline 16/16; fake oracle unchanged (citation 0.714).

Verdict: #49 PASS. vLLM container left running only for the #41
reranker experiment that follows; remove with
`docker rm -f wave3-vllm` when done.
