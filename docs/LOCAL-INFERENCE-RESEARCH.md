# Local inference research — engines, models, and output structure

Status: waves 1–2 measured on the dev machine (2026-12-10); wave 3
(engine shoot-out) planned. Question: which local inference stack runs
this architecture **stably and fast** — schema-reliable structured plans
at ~1 s, not 10 s — on a Windows host with an RTX 4060 Ti (16 GB)?

Reproduce: `uv run python scripts/bench_local_inference.py --help`
(results JSON under `evaluations/bench/`).

## 1. Workload profile (what we are actually optimizing)

Measured from the bounded live run (issue #42) and planner code:

- Generation: 1 (rarely 2 with repair) structured plan call per run.
  Prompt ≈ 130 tokens (route guidance + request), ideal output ≈ 50
  tokens. **Single-stream latency and first-try validity dominate**;
  concurrent throughput is irrelevant unless live load grows beyond the
  fake-provider demo profile (2 Locust users).
- Embeddings: corpus ingest (35 chunks, batch) + single-query embeds.
- Hard requirement: output must validate against `AgentPlan`
  (unique steps, allowed route) — today enforced by Pydantic +
  deterministic route table + one repair.

Any engine recommendation that optimizes the wrong axis (aggregate
throughput) will look great in a blog table and change nothing here.

## 2. Engine landscape (2026-12, literature)

Sources: ComputingForGeeks (Oct 2026, rented 4090/L40S/5090),
Sharven Rane (Nov 2026, RTX 5070 Ti 16 GB, Windows 11 + WSL2/Docker),
Ringarc Labs (Aug 2026, 16 GB card), vendor docs. All numbers below are
single-model, same-GPU comparisons from those sources.

| Engine | Runtime core | Windows | Structured output | Concurrency story | Notes |
|---|---|---|---|---|---|
| Ollama 0.40.x | llama.cpp (`llama-server` subprocess since May 2026, PR #16031) | native | OpenAI-compat parse; native `/api/chat` format=grammar | `OLLAMA_NUM_PARALLEL` default 1; scales poorly | best UX/model library; MLX on Apple silicon |
| llama.cpp `llama-server` | itself (GGUF) | native CUDA/Vulkan builds | JSON-schema→GBNF grammar at decode time; enum/length/pattern enforced, `uniqueItems` **ignored** | slots + continuous batching, `--kv-unified`, prompt cache | most control, zero wrapper overhead |
| LM Studio 0.4.x | llama.cpp (Win) / MLX (Mac) | native | via llama.cpp server mode | 4 parallel slots default | GUI + `lms` CLI server (port 1234) |
| vLLM 0.33 | PagedAttention (safetensors AWQ/FP8/NVFP4) | **WSL2/Docker only** | XGrammar constrained decoding | continuous batching: 3–28× Ollama aggregate at 8–32 streams | ~2 min startup, reserves most VRAM by default |
| SGLang 0.5.x | RadixAttention (safetensors) | WSL2/Docker | XGrammar/llguidance | comparable to vLLM ≤4 streams, falls behind at 16 | strong prefix reuse for agent loops |

Findings that matter here:

- **Single stream: parity within ~10%.** 5070 Ti/Qwen3.5-9B: llama.cpp
  124.2 tok/s, Ollama 122.2, vLLM AWQ 115.7, SGLang 117.7. 4090/Mistral-class:
  Ollama/LM Studio TTFT ≈ vLLM at 512-token prompts.
- **Concurrency is the only big divergence:** at 16 streams vLLM NVFP4
  hit 1,360 tok/s aggregate vs 634 (llama.cpp) vs ~500 (Ollama).
- **Long-prompt prefill:** vLLM NVFP4 ~4× llama.cpp (20,677 vs 5,049
  tok/s at ~1,900 prompt tokens). Our prompts are ~130 tokens — moot.
- **Grammar ≠ semantics:** decode-time grammars guarantee shape/enums,
  never route correctness or array uniqueness (llama.cpp ignores
  `uniqueItems`). The deterministic route validator stays necessary on
  every engine.

Installed here: Ollama 0.40.6, LM Studio 0.4.30 (`lms` CLI present),
WSL2 Ubuntu (vLLM via Docker feasible), no standalone llama.cpp yet.

## 3. Measured waves 1–2 (this machine, RTX 4060 Ti 16 GB)

Workload: 8 planner prompts (inventory/sales/clarify×2/causation/
unsupported/transfer/policy) × 3 repeats, route-guidance system prompt.
Configs: **A** OpenAI-compat `chat.completions.parse` (current prod
path), **B** Ollama native `/api/chat` + JSON-schema grammar,
think off, temp 0; **C** native with thinking on; **D** route-enum
schema (below), native, think off.

### 3.1 Steps-array schema (current `AgentPlan`)

| Model / config | Schema-valid | Route-valid | Intent acc. | Median latency | Out tokens |
|---|---:|---:|---:|---:|---:|
| qwen3:8b A (thinking) | 0.88 | 0.62 | 0.38 | 10.56 s | ~490 |
| qwen3:8b B (think off) | 0.12 | 0.12 | 0.12 | 1.44 s | ~60 |
| qwen3:8b C (thinking) | 0.83 | 0.71 | 0.33 | 8.85 s | ~361 |
| qwen2.5:7b **A** | 0.62 | 0.54 | 0.29 | 0.97 s | ~41 |
| qwen2.5:7b B | 0.25 | 0.25 | 0.25 | 0.98 s | ~44 |
| llama3.1:8b A | 0.62 | 0.38 | 0.17 | 1.16 s | ~48 |
| llama3.1:8b B | 0.50 | 0.50 | 0.12 | 0.93 s | ~38 |

Root cause (verified by raw outputs): without thinking, **every** model
pads `steps` to `maxItems` with duplicates —
`["sales","sales","sales","sales"]` — because grammars cannot enforce
`uniqueItems` and small models fill arrays. Qwen3 only dedupes when it
reasons out loud (360–490 reasoning+answer tokens, 9–11 s).
First-try intent accuracy is model-bound mainly on clarify/unsupported
discrimination; the planner's repair + route validator absorb part of
this in production (bounded live eval passed 12/12 cases end-to-end).

### 3.2 Route-enum schema (candidate structure)

Replace free `steps[]` with one grammar-enforced enum field
`route ∈ {inventory, sales, sales_inventory, transfer_*,
policy, none}`; steps are derived deterministically; intent↔route
consistency is checked in code (the existing route table, inverted).

| Model (native, think off, temp 0) | Schema-valid | Consistent | Intent acc. | Median latency | Out tokens |
|---|---:|---:|---:|---:|---:|
| qwen3:8b | **1.00** | **1.00** | 0.75 | 1.11 s | ~44 |
| qwen2.5:7b-instruct | **1.00** | 0.88 | 0.50 | 1.12 s | ~46 |
| llama3.1:8b | **1.00** | 0.75 | 0.25 | 0.98 s | ~38 |

Schema validity becomes a non-issue on every engine that enforces enum
grammars; remaining error is *semantic* (wrong intent/route pairing —
caught deterministically, repairable). Planner latency drops ~10×.

### 3.3 Model-size sweep below 9B (route-enum, native, think off)

Qwen3 ladder on the same workload (production route-enum schema,
`evaluations/bench/2026-12-10-sweep-qwen3-*.json`):

| Model | Size | Schema | Consistent | Intent acc. | Median latency |
|---|---:|---:|---:|---:|---:|
| qwen3:8b | 5.2 GB | 1.00 | 0.92 | **0.75** | 1.11 s |
| qwen3:4b | 2.5 GB | 1.00 | **1.00** | 0.62 | 0.94 s |
| qwen3:1.7b | 1.4 GB | 1.00 | 0.96 | 0.50 | 0.49 s |
| qwen3:0.6b | 0.5 GB | 1.00 | 1.00 | 0.38 | 0.34 s |

Reading: structure validity is size-independent (route-enum + grammar);
*intent discrimination* is the capacity axis — errors concentrate in
clarify/unsupported routing at every size (8B gets `unsupported` right,
≤4B miss it; 0.6B fails even inventory/sales). Consistency
(intent↔route pairing) does not degrade monotonically (4B/0.6B perfect,
8B slips twice on transfer codes). Bench `intent_ok` is stricter than
the eval pass criteria (ambiguous cases pass on COMPLETED + zero
writes), and the planner's one repair absorbs consistency slips —
production choice therefore favors 8B for intent quality, 4B if
latency/VRAM pressure dominates. Route-enum migration itself is
verified end-to-end: bounded live eval 12/12, one generation call per
planner case, zero repairs (`evaluations/reports/2026-12-10-routeenum/`).

### 3.4 Embeddings

`nomic-embed-text` (768d): 35-chunk corpus batch 6.62 s cold,
single query 0.21 s. Not a bottleneck; engine choice here is free.

## 4. Recommendation

1. **Fix the structure first (engine-independent):** migrate `AgentPlan`
   to route-enum (`schema_version` 2, `steps` derived via the existing
   route table). This is the single largest measured win (~10× latency,
   schema validity → 1.00 by construction) and it makes fast
   non-thinking models viable. Keep deterministic consistency validation
   + one repair; grammar guarantees shape, code guarantees routes.
2. **Engine: keep Ollama until wave 3 proves otherwise.** Literature
   says single-stream engines are within ~10%; our SLO is single-run
   latency + validity, not aggregate throughput. Ollama already wraps
   the same llama.cpp core; switching buys control (grammar details,
   slot tuning, prompt cache), not speed.
3. **Model (current best measured):** qwen3:8b, thinking **off** +
   route-enum (intent 0.75, ~1.1 s). Size sweep (§3.3): 4B is a viable
   fallback (consistent 1.00, intent 0.62, 0.94 s); ≤1.7B intent
   discrimination degrades below production comfort. qwen2.5:7b
   (0.88 consistent) and llama3.1:8b (intent 0.25) trail.
4. **#41 reranker implication:** with route-enum, a bounded local judge
   call costs ~1 s instead of ~10 s — retest semantic reranking for the
   tied RAG cases under wave 3; deterministic selection remains the
   default until a judge *measurably* beats 0.714 at recall ≥ 0.85.

## 5. Wave 3 plan (engine shoot-out, same workload)

Same 8 prompts × route-enum schema via OpenAI-compatible endpoints,
concurrency 1/4/8, repeats ≥3; metrics: schema/consistency/intent,
p50/p95 latency, tok/s, peak VRAM, startup time.

1. **llama.cpp direct:** Windows CUDA release zip + unsloth
   Qwen3-8B-GGUF Q4_K_M; `llama-server -ngl 99 --jinja -fa on
   --kv-unified -np 4` + `response_format: json_schema` (grammar).
2. **LM Studio server:** `lms server start`, load same-class GGUF.
3. **vLLM (WSL2/Docker):** `vllm/vllm-openai` image, Qwen3-8B AWQ
   (or NVFP4) checkpoint, `--structured-outputs` (xgrammar),
   `--gpu-memory-utilization 0.85` cap for workstation sharing.
   Expect: single-stream ≈ parity, concurrency win, 2-min startup —
   adopt only if a concurrent-live requirement appears.

Re-run waves on every engine/model upgrade; versions in this space move
monthly and yesterday's numbers expire (all bench JSONs are committed
under `evaluations/bench/`).

## 6. References

- ComputingForGeeks, "Ollama vs vLLM vs llama.cpp: Speed Benchmarked" (2026-10-14; vLLM 0.31 / llama.cpp / Ollama 0.35.1, rented 4090/L40S/5090).
- S. Rane, "Local LLM engines on an RTX 5070 Ti compared" (2026-11-16; llama.cpp b12441, Ollama 0.40.16, vLLM 0.33.0, SGLang 0.5.23).
- Ringarc Labs local-inference comparison (2026-08-07, 16 GB card).
- llama.cpp server README + json-schema-to-grammar docs (GBNF enforcement, uniqueItems unsupported).
- Local measurements: `evaluations/bench/2026-12-10-*.json` (this repo, waves 1–2).
