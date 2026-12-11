# Evidence — Issue #41 cross-encoder experiment + authority draft (2026-12-11)

Issue: https://github.com/kefyusuf/retailops/issues/41
Branch: `research/cross-encoder-reranker`. Outcome: experiment negative;
authority proposal drafted for owner decision. No production changes.

## Cross-encoder experiment

Setup: `BAAI/bge-reranker-v2-m3` on vLLM 0.33.0 (`--runner pooling`,
port 8003, HF cache volume shared with wave-3). Endpoint `/rerank`
verified against strict schema relevance (gold 0.993 vs tangential
0.045 on a probe). Script: `scripts/bench_cross_encoder.py`; pool =
chunks matching ≥2 terms from eval DB; judge script's deterministic
variant A as baseline. Data: `evaluations/bench/2026-12-11-cross-encoder.json`.

Results (precision/recall): A 0.667/1.0 · B top5 0.429/1.0 ·
C abs≥0.5 0.526/1.0 · D rel 0.526/1.0 · E filtered 0.667/1.0 ·
F top1 0.700/0.7. Rerank latency median 0.018 s/query — speed is not
the obstacle; discrimination is: tied cases score gold≈tangential
(RAG-01 0.987 vs 0.966; RAG-04 tangential wins 0.784 vs 0.627;
RAG-06 0.934 vs 0.912/0.901). Same wall as the generative judge (§6
of docs/LOCAL-INFERENCE-RESEARCH.md): relevance ≠ authority.

(A is 0.667 here vs frozen 0.714 because the eval DB also contains
RAG-11..14 mutation chunks; frozen numbers unchanged.)

Ops notes: vLLM 0.33 needs `--runner pooling` (not `--task embed`)
for rerankers; model download landed in the shared `wave3-hf-cache`
volume. Container removed after the experiment.

## Authority draft (owner decision pending)

`docs/AUTHORITY-MAP-DRAFT.md`: per-topic canonical/supporting mapping
for all 17 documents derived from corpus scope + binder gold
definitions, tie-band selection rule sketch, safety invariants, and
simulated frozen-eval effect (precision 1.00 @ recall 1.0 *if*
approved as written — a proposal consequence, not a measurement).
Two flagged owner decision points: transfer-limits canonical
(POL-TRANSFER vs dedicated POL-TRANSFER-LIMITS) and reserve-rule
standalone vs transfer-eligibility overlap.

## Decision state

- Deterministic selection (0.714 @ recall 1.0) remains production.
- #41 stays open awaiting owner approval/edit/rejection of the
  authority draft; implementation (manifest metadata + tie-band
  rule + graded-relevance dual metrics) follows approval only.
