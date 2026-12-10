# Evidence — Issue #46 part 2: wave-3 engine shoot-out (2026-12-10)

Issue: https://github.com/kefyusuf/retailops/issues/46 (part 2 of 2).
Full methodology/tables: `docs/LOCAL-INFERENCE-RESEARCH.md` §5.
Raw data: `evaluations/bench/2026-12-10-wave3-*.json`.

## Setup verified on this machine (RTX 4060 Ti 16 GB, Windows + WSL2)

| Engine | Version / weights | Endpoint |
|---|---|---|
| llama.cpp | b13145 win-cuda-12.4 + cudart zip, unsloth Qwen3-8B GGUF Q4_K_M, `-ngl 99 -np 4 --jinja` | 127.0.0.1:8081 |
| LM Studio | 0.4.30 server, same GGUF copied to `~/.lmstudio/models/unsloth/Qwen3-8B-GGUF` | 127.0.0.1:1234 |
| vLLM | 0.33.0 Docker (WSL2), Qwen/Qwen3-8B-AWQ, `--gpu-memory-utilization 0.85` | 127.0.0.1:8002 |

## Results (8 planner prompts × 3 repeats, route-enum, temp 0)

| Engine | c1 med/p95 | c4 med | c8 med | Schema | Route | Intent |
|---|---:|---:|---:|---:|---:|---:|
| llama-server | 1.11s / 1.60s | 1.62s | 2.91s | 1.00 | 1.00 | .62–.75 |
| LM Studio (reasoning_effort=none) | 1.15s / 1.36s | 1.51s | 2.93s | 1.00 | 1.00 | .62 |
| vLLM (no template kwargs) | **0.94s / 2.21s** | **0.99s** | **1.07s** | 1.00 | 1.00 | .75 |

(Ollama native think-off reference from wave 2: 1.11s median @c1.)

## Findings that changed production code

1. Adapter sent no temperature → vLLM fell back to the model's
   generation_config (0.6) and degenerated on the refund prompt
   (8192 tokens, LengthFinishReasonError). Fix (this branch, RED→GREEN):
   pin `temperature=0`, wire `max_output_tokens` (planner caps 1024),
   map length-truncation to repair-eligible `ProviderOutputError`.
   Unit suite: 130 passed. Re-probe vs vLLM: 4/4 prompts first-attempt
   ≤1.44 s via config-only provider (base_url + dummy key + AWQ model).
2. llama.cpp win-cuda zip needs the separate cudart zip or it silently
   runs on CPU (~9 tok/s). With cudart: 7.7 GB VRAM, ~48 tok/s.
3. LM Studio ignores `chat_template_kwargs`; `reasoning_effort: none`
   is the working switch (11.3s→1.15s median). Its llama-server child
   survives `lms server stop` (kill by PID to free VRAM).
4. vLLM + `enable_thinking=false` kwargs → whitespace loop to
   max_tokens on policy/unsupported prompts (schema 0.75, p95 ~20 s).
   Without kwargs the AWQ template defaults thinking off (perfect).

## Decision recorded

- Default remains Ollama (zero ops overhead, same single-stream speed).
- vLLM is the measured generation alternative — flat latency under
  concurrency — adoptable by configuration alone for planner calls.
- Follow-up (new issue): split generation/embedding provider
  composition so vLLM generation can pair with Ollama nomic embeddings
  in the full report path; until then the full live report stays on
  Ollama (verified 12/12 in part 1).
- Cleanup done after bench: vLLM container removed, llama-server /
  LM Studio stopped, Ollama restarted.

Verdict: #46 part 2 PASS (shoot-out complete, decision recorded).
