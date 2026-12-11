# Evidence — Issue #41 LLM-judge reranker experiment (2026-12-11)

Issue: https://github.com/kefyusuf/retailops/issues/41
Branch: `research/reranker-judge`. Outcome: **negative — no integration**.

## Method

`scripts/bench_reranker.py` against eval-corpus chunks in PostgreSQL
(profile from mixed-provider report run). Judge: Qwen/Qwen3-8B-AWQ on
vLLM (127.0.0.1:8002), temperature 0, JSON-schema verdict
`{relevant: bool}`, ~0.18 s/call median (32 calls/run). Pool per query:
chunks with ≥2 matched terms (production floor). Variants:
A production deterministic selection, B judge-only, C judge-filtered A.
Two prompts: standard relevance, strict direct-answer.

## Results (`evaluations/bench/2026-12-11-reranker-judge*.json`)

| Variant | Precision | Recall |
|---|---:|---:|
| A deterministic | 0.667 (10/15)* | 1.0 |
| B judge-only | 0.444 (12/27) | 1.0 |
| C judge-filtered | 0.667 (10/15) | 1.0 |
| C′ strict judge-filtered | 0.643 (9/14) | 0.9 (loses RAG-09 TR gold) |

\*Eval DB also holds RAG-11..14 mutation chunks; frozen-eval A is
0.714 (10/14) on the clean corpus — see
`planning/evidence-issue41-citation-2026-12-10.md`.

Per-case: judge marks tangential chunks relevant in every tied case
(RAG-01 POL-RESERVE, RAG-04 POL-APPROVAL, RAG-06 POL-DATA-QUALITY +
POL-SALES-ANOMALY) under both prompts. Filtered sets are therefore
identical to deterministic where it matters, and strictly worse
elsewhere (extra pool false-positives in B; RAG-09 loss in C′).

## Conclusion

Gold here is document *authority* (canonical policy), not textual
relevance — tied tangential excerpts genuinely state related rules, so
an 8B relevance judge cannot recover the gold definition, and larger
judges would still be guessing authority. No reranker integrated;
deterministic selection (0.714 @ recall 1.0, frozen) remains
production. #41 stays open as an explicit residual: closing the last
0.24 of precision needs either corpus authority signals (policy-key
precedence) or a gold redefinition — both out of scope without owner
decision. vLLM container removed after the experiment.
