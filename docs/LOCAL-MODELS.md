# Local models (Ollama) — stable local operation

The project goal is running this architecture stably with **local models**.
The deterministic fake provider remains the CI/default path; a local Ollama
server is the supported measured path. No frontier/paid API is required, and
no credentials are involved: Ollama's OpenAI-compatible endpoint is keyless.

## Verified local configuration (2026-12-10)

| Component | Verified value |
|---|---|
| Ollama | 0.40.6 (host install, loopback `127.0.0.1:11434`) |
| Generation model | `qwen3:8b` (Q4_K_M, tools + structured output capable) |
| Embedding model | `nomic-embed-text` (768 dimensions) |
| GPU | NVIDIA RTX 4060 Ti 16 GB (CPU inference also works, slower) |

Other OpenAI-compatible local servers can be used by pointing
`RETAILOPS_OLLAMA_BASE_URL` at them, but only the configuration above is
measured. The embedding profile is pinned to 768 dimensions for
`nomic-embed-text*`; a different embedding model/dimension requires a fresh
ingestion profile (chunks are never mixed across profiles).

## Setup

```bash
ollama pull qwen3:8b
ollama pull nomic-embed-text
ollama list   # both models present
```

Generation uses `chat.completions.parse` (structured JSON schema) first and
falls back to `responses.parse` only when the chat surface is absent:
measured on Ollama, the Responses surface did not enforce the plan schema
(free-text steps), while Chat Completions returned schema-valid plans.

> **Research update (2026-12-10):** engine/model/output-structure waves
> 1–2 are measured in [LOCAL-INFERENCE-RESEARCH.md](LOCAL-INFERENCE-RESEARCH.md).
> Headlines: Qwen3 thinking costs ~9–11 s/plan vs ~1.1 s think-off; the
> free `steps[]` array schema fails for every small model without
> thinking (duplicate padding — grammars ignore `uniqueItems`), while a
> route-enum schema is 100% schema-valid on all three measured models.
> Engine choice (Ollama vs llama.cpp vs vLLM) is a wave-3 shoot-out;
> single-stream literature shows parity within ~10%.

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `RETAILOPS_LLM_PROVIDER` | `fake` | `fake` \| `ollama` \| `openai` \| `deepseek` ([hosted](DEEPSEEK.md)) |
| `RETAILOPS_OLLAMA_BASE_URL` | `http://127.0.0.1:11434/v1` | OpenAI-compatible base URL of the local server |
| `RETAILOPS_OLLAMA_MODEL` | `qwen3:8b` | generation model |
| `RETAILOPS_OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | embedding model |

Inside Compose on Windows/macOS use
`RETAILOPS_OLLAMA_BASE_URL=http://host.docker.internal:11434/v1`; on a Linux
host use the host loopback/gateway address of your Ollama bind. Keep Ollama
bound to loopback: it has no authentication of its own.

## Measured alternative: vLLM via Docker (WSL2)

Wave-3 shoot-out ([LOCAL-INFERENCE-RESEARCH.md](LOCAL-INFERENCE-RESEARCH.md) §5):
vLLM 0.33.0 (AWQ) matched schema/route validity 1.00 at the lowest,
flattest latency (median 0.94 s @c1 → 1.07 s @c8). It is usable today
**by configuration only** through the OpenAI-compatible provider:

```bash
docker run -d --gpus all -p 8002:8000 --name retailops-vllm \
  -e VLLM_NO_USAGE_STATS=1 vllm/vllm-openai:v0.33.0 \
  --model Qwen/Qwen3-8B-AWQ --max-model-len 8192 --gpu-memory-utilization 0.85

RETAILOPS_LLM_PROVIDER=openai \
RETAILOPS_OPENAI_BASE_URL=http://127.0.0.1:8002/v1 \
RETAILOPS_OPENAI_API_KEY=dummy-local \
RETAILOPS_LLM_MODEL=Qwen/Qwen3-8B-AWQ \
  # planner only; RAG embeddings still need an embedding-capable provider
```

Mixed-engine composition is supported (issue #49): generation and
embeddings are configured independently via `RETAILOPS_LLM_PROVIDER`
(generation) and `RETAILOPS_EMBEDDING_PROVIDER` (embeddings, default:
follow generation). Verified bounded live run: vLLM generation +
Ollama `nomic-embed-text` embeddings → 12/12 cases, planner calls
0.7–2.9 s (vs 5–19 s thinking-bound single-provider path), fake oracle
unchanged (`evaluations/reports/2026-12-11-mixed-vllm-ollama/`).

Caveats measured: do **not** send `chat_template_kwargs`
(enable_thinking) to this vLLM/AWQ stack (whitespace-loop degeneration
on some prompts); the adapter pins temperature=0 and caps output
tokens. VRAM reservation is 85% of the card and cold start is minutes
(model download + compile). The deterministic fake provider remains
the default everywhere.

## Smoke test (opt-in, never in deterministic CI)

```bash
RETAILOPS_LLM_PROVIDER=ollama uv run pytest -m live tests/live/test_ollama_live.py -q
```

Skips cleanly when the server/models are unavailable.

## Bounded live evaluation

Explicit cap: at most `--live-max-cases` cases (planner-driven cases are
prioritized, then dataset order) times `--live-repeats` repeats, synthetic
data only, cost 0 (local compute). Example (12 cases, 1 repeat):

```bash
RETAILOPS_DATABASE_URL=postgresql+psycopg://retailops:<local-password>@127.0.0.1:5432/retailops \
RETAILOPS_LLM_PROVIDER=ollama \
uv run python -m retailops.evaluations.report \
  --repeats 1 --live-repeats 1 --live-max-cases 12 \
  --out-dir evaluations/reports/<date>-local
```

The report separates fake-provider oracle metrics from live results, and
records the evaluated commit, model, case set, repeats, latency, token usage
(`usage` per case and aggregated; embeddings are not token-billed locally),
cost (0.0 local / unknown for metered APIs), and the same-provider
single-agent baseline over its applicable direct-tool normal cases.
Planner-dependent cases have no baseline counterpart; no multi-agent quality
advantage is claimed unless the measured report shows one.

## Troubleshooting

- **Connection refused on 11434** — Ollama server not running
  (`ollama serve`); check `curl http://127.0.0.1:11434/api/tags`.
- **Model not found** — pull the exact model ids above; the live smoke test
  skips instead of failing when they are absent.
- **Embedding dimension mismatch** — query/ingest profiles differ; re-ingest
  the corpus with the same provider profile (the report CLI recreates its
  eval schemas per run).
- **Very slow first plan** — model load on first use; subsequent calls reuse
  the resident model. Reduce `--live-max-cases` for quick checks.
- **Invalid model output** — the planner retries once with a repair prompt;
  repeated schema failures surface as case failures in the report, never as
  silent fallbacks to the fake provider.
