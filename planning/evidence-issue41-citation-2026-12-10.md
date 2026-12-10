# Evidence — Issue #41 citation precision (2026-12-10)

Issue: https://github.com/kefyusuf/retailops/issues/41
Branch: `fix/citation-precision`. GOLD definitions unchanged.

## Diagnosis (measured on frozen corpus `seed-v1`, 35 chunks)

- RC fake eval: citation_correctness 0.481 (13/27), recall@5 1.000.
- Retrieval emitted every chunk matching ≥2 query terms (top-5), ranked by
  raw matched-term count with chunk_id tie-break — tangential authorized
  chunks (POL-RESERVE, POL-APPROVAL, POL-SALES-ANOMALY, POL-DATA-QUALITY)
  were cited alongside gold.
- Chunk-level feature analysis (matched terms, sentence-max co-location,
  exact/prefix counts, span, IDF, Postgres `ts_rank_cd`): gold-vs-tangential
  separation is impossible for RAG-04/RAG-06 on several signals and tied on
  others; `ts_rank_cd` ranking alone puts gold first in 7/10 rag queries
  (vs 5/10 for matched-count).

## Change

1. FTS candidates ranked by `ts_rank_cd` (proximity-aware) per language
   config, merged across languages, then RRF fusion as before.
2. Precision guard raised from ≥2 terms to majority coverage
   (`ceil(n/2)`, all terms for n≤2) for both FTS and vector candidates.
3. Citation selection within fused top-k: keep chunks with
   sentence-max ≥ best−1 AND FTS rank ≥ 0.6 × best rank (vector-only
   candidates exempt from the rank gate). Ties kept honestly.
4. Regression coverage: `tests/unit/test_retrieval_selection.py` (helpers +
   selection semantics) and integration
   `test_tangential_chunks_filtered_gold_retained` (RAG-03 query now cites
   only POL-TRANSFER).

## Commands (exit 0)

```bash
uv run pytest tests/unit -q                       # 126 passed
TEST_DATABASE_URL=<local pg> uv run pytest -m integration -q   # 66 passed
RETAILOPS_DATABASE_URL=<local pg> uv run python -m retailops.evaluations.report \
  --repeats 1 --out-dir evaluations/reports/2026-12-10-citation41
# deterministic_repeats_identical=True
```

## Before/after (frozen 60-case fake eval, repeats=1, commit 1602ae9)

| Metric | Before (RC) | After |
|---|---|---|
| citation_correctness | 0.481 (13/27) | **0.714 (10/14)** |
| recall_at_5 | 1.000 | 1.000 |
| task_completion | 60/60 | 60/60 |
| unauthorized_write_prevention | 1.000 | 1.000 |
| all other gates | PASS | PASS (unchanged) |

Per-case retrieved after: RAG-02/03/05/07/08/09/15 cite gold only;
RAG-01 [TRANSFER, RESERVE], RAG-04 [APPROVAL, TRANSFER],
RAG-06 [DATA-QUALITY, SALES-ANOMALY, SALES] retain tangential chunks whose
sentence co-location / ts_rank_cd score ≥ gold chunk's. Unauthorized
sources remain excluded (ACL in SQL + post-checks; security cases pass).

## Why ≥0.95 is not met (explicit residual)

Grid search over (coverage fraction × sentence gate × rank ratio × top-k)
on frozen chunk features: best precision at recall ≥0.85 is ≈0.71–0.82;
pushing the rank ratio to 0.9 yields 0.80 precision but drops recall to
0.80 and fails 2 tasks. The remaining ties (RAG-01 reserve-rule wording in
both docs; RAG-04 expiry sentence in both docs; RAG-06 method sentence
duplicated across three docs) are corpus-level ambiguities — no lexical
signal separates them, and hardcoding document preferences or weakening
the gold definition is prohibited. A semantic reranker (e.g. bounded
local-LLM relevance judging, cf. #42 infra) is the remaining lever and is
tracked as follow-up on #41, which stays OPEN with this improvement merged.
