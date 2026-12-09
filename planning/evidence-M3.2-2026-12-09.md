# Work unit evidence — M3.2 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M3.2 — Hybrid retrieval and Policy Agent (M3)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #15, branch `m3.2-hybrid-policy`, RED then GREEN commits, PR merge.
- Base commit: `c3e31a5` (M3.1 merge).
- Approved contracts: RAG-SPECIFICATION (hybrid RRF k=60, ACL pre-filter + post-verify,
  exact search first, citations, abstain on missing/conflicting), AGENT-CONTRACT
  policy route, ADR-003/004.
- Scope: `rag/retrieval.py` (FTS english/turkish configs with OR term semantics +
  matched-term rerank, exact cosine, RRF fusion, lexical-grounding abstention);
  `policies/rules.py` (versioned rule config separate from document text,
  numeric-conflict detection, transfer eligibility decisions);
  gateway `search_company_policies` wired to an injected retriever
  (typed CitationOut/SearchPoliciesResult); graph policy node emits
  policy_evidence/policy_abstention/policy_decision findings; Celery composition
  wires the real RetrievalService. No approval/write path (M4 owns the gate).
- RED: unit policy-rule tests + graph retriever test + hybrid retrieval
  integration failed at collection (modules absent), exit 2.
- GREEN: policy rules unit 5 passed (within-limit eligible, over-limit rejected,
  no-citation abstain, numeric conflict detected/agreed); graph policy-evidence
  test passed; hybrid retrieval integration 6 passed — seeded citation correct
  (document/revision/chunk/anchor/hash), Turkish query matched POL-DEPO-TR,
  cross-scope (region and role) excluded, stale revision's unique phrase absent
  and only revision 3 cited, nonsense query abstained, **Recall@5 = 1.0**
  (5/5 labeled queries; per-query recorded in test output history — transfer,
  counting, depo, sales, currency all hit gold docs in top-5).
  Full integration suite 34 passed; deterministic 88 passed.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_policy_rules.py tests/unit/test_agent_graph.py tests/integration/test_hybrid_retrieval.py -q` | 2 | collection errors (modules absent) | PASS (RED) | RED commit |
| Policy rules + graph policy | `uv run pytest tests/unit/test_policy_rules.py tests/unit/test_agent_graph.py -q` | 0 | 11 passed | PASS | `tests/unit/test_policy_rules.py` |
| Hybrid retrieval integration | `TEST_DATABASE_URL=... uv run pytest tests/integration/test_hybrid_retrieval.py -q` | 0 | 6 passed; Recall@5 1.0 on 5 labeled queries | PASS | `tests/integration/test_hybrid_retrieval.py` |
| All integration | `TEST_DATABASE_URL=... uv run pytest -m integration -q` | 0 | 34 passed | PASS | — |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | 88 passed, 35 deselected | PASS | — |
| Types/lint/format/static | mypy strict (51 files); ruff; validator | 0 | clean | PASS | — |

### Failed attempts preserved

1. JSONB ACL used the `&&` overlap operator, which PostgreSQL does not define
   for jsonb (`UndefinedFunction`) → re-expressed as per-region `@>` contains.
   Casting a pre-dumped JSON string double-encoded and matched nothing
   (0 rows) → cast Python lists instead (verified interactively against PG).
2. `plainto_tsquery`/`websearch_to_tsquery` AND all terms, so natural questions
   spanning sections (e.g. “fifty” in Limits, “same region” in Eligibility)
   matched nothing; headings were also absent from chunk text (Turkish “depo”
   only in a heading). Fixed by OR term conditions with matched-term reranking
   and heading-prefixed stored chunk text (M3.1 ingestion updated accordingly).
3. Fake-provider embeddings are hash noise: vector-only nearest neighbours for a
   nonsense query scored *higher* similarity (0.65) than relevant ones (0.57).
   Retrieval therefore requires lexical grounding — zero FTS candidates means
   abstention regardless of vector neighbours (documented limitation: purely
   synonymous queries without lexical overlap abstain in this demo design).

## Self-review

- **Correctness:** ACL applied in SQL before ranking and re-verified per citation;
  only ACTIVE revisions of the pinned profile are searched; RRF k=60 with
  chunk_id tie-break is deterministic; citations carry revision/chunk/anchor/hash.
- **Boundary:** retrieved text is data (citations/excerpts) — the policy node
  cannot execute instructions from it, cannot approve, and cannot write;
  rule decisions come from versioned config, never from document text.
- **Alternatives:** OR term FTS + client rerank vs AND tsquery (chosen for
  question-style queries over chunked sections); lexical-grounding requirement
  vs similarity threshold (threshold rejected: fake-embedding measurements above
  show it cannot separate relevance here; with real embeddings this choice
  trades synonym-only recall for abstention safety — recorded).
- **Unverified claims:** Recall@5 with real OpenAI embeddings (M5.3 live runs);
  approximate (HNSW) search — exact search retained per ADR-003 for this corpus size.

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M3.2 VERIFIED at merge.
- Next: M3.3 (Postgres checkpointer + memory lifecycle) under the same directive/workflow.
