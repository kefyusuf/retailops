# Evidence — Issue #41 source-authority implementation (2026-12-11)

Issue: https://github.com/kefyusuf/retailops/issues/41
Branch: `feat/authority-citation`. Owner approval: authority draft
approved as written 2026-12-11 (including transfer-limits canonical =
POL-TRANSFER and standalone reserve-rule = POL-RESERVE).

## Implementation

- Governance data: `canonical_for` topics per document in
  `fixtures/documents/manifest.json` (17 docs), loaded by
  `ManifestEntry`, persisted on `documents.canonical_for` (JSONB,
  migration 0009), written by ingestion (manifest path; direct ingest
  updates when provided).
- Topic inference: `retailops/rag/authority.py` — versioned keyword
  table, single best-scoring topic (priority order on ties).
- Selection: after existing relative-coverage/sentence/rank gates,
  within the tie band (sentence ≤ canonical best AND rank ≥ 0.85×
  canonical best) non-canonical documents are dropped. Canonical
  citations are never dropped; no canonical candidate ⇒ no-op.
- Measurement: `citation_acceptable` (gold ∪ related/supporting)
  reported alongside strict `citation_correctness`; gate stays on
  the strict metric.

## Gates (commands, exit 0)

```bash
uv run pytest tests/unit -q            # 138 passed
TEST_DATABASE_URL=<local pg> uv run pytest -m integration -q   # 68 passed
uv run ruff check . / format --check touched files             # clean
uv run mypy apps/api/src                                        # clean
RETAILOPS_DATABASE_URL=<local pg> uv run alembic upgrade head   # 0008 -> 0009 verified
RETAILOPS_DATABASE_URL=<local pg> uv run python -m retailops.evaluations.report \
  --repeats 1 --out-dir evaluations/reports/2026-12-11-authority
# deterministic_repeats_identical=True @8353d35
```

## Measured outcome (frozen 60-case fake eval)

| Metric | Before | After |
|---|---|---|
| citation_correctness (strict gold) | 0.714 (10/14) | **1.000 (10/10)** |
| citation_acceptable (gold ∪ supporting) | — (new) | 1.000 (10/10) |
| recall_at_5 | 1.000 | 1.000 |
| task_completion | 60/60 | 60/60 |
| gates | 9 PASS + citation FAIL | **all PASS** |

Per-case: RAG-01 [TRANSFER], RAG-02 [TRANSFER], RAG-03 [TRANSFER],
RAG-04 [TRANSFER], RAG-05 [APPROVAL], RAG-06/07/08 [SALES],
RAG-09 [RETURN], RAG-15 [TRANSFER] — exactly gold-only everywhere,
matching the draft's simulated effect. Unauthorized sources remain
excluded (ACL unchanged; security cases pass).

Verdict: #41 PASS — ≥0.95 strict gate met by an explicit,
owner-approved authority mechanism (not metric redefinition); the
acceptable tier is reported transparently alongside.
