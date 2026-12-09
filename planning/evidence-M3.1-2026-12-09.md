# Work unit evidence — M3.1 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M3.1 — Document ingestion and versioning (M3)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #13, branch `m3.1-document-ingestion`, RED then GREEN commits, PR merge.
- Base commit: `fbf0f3b` (M2.3 merge).
- Approved contracts: RAG-SPECIFICATION (bounds, chunking defaults, activation
  atomicity, ACL), DATA-MODEL (documents/revisions/chunks), ADR-003.
- Scope: 17-document synthetic corpus + manifest; bounded UTF-8 parser;
  heading-aware chunking (350w/50 overlap); documents/document_revisions/chunks
  schema (migration 0004, pgvector column, one-ACTIVE partial unique index);
  `IngestionService` (admin-only, embed-before-write, idempotent dedupe,
  immutable-revision conflict, stale-revision guard, atomic activation);
  documents API (admin multipart ingest 202, scoped active listing);
  seed CLI. Retrieval itself is M3.2.
- RED: parser/chunking unit tests and ingestion integration tests failed at
  collection (modules absent), exit 2.
- GREEN: parser/chunking 5 passed; ingestion integration 8 passed (incl. corpus
  manifest: 17 documents ACTIVE, 35 chunks in Compose seed); all integration
  suites 28 passed after fixture isolation fixes; deterministic suite 83 passed.
  Compose smoke: migration `0004 (head)`, `python -m retailops.rag.seed` →
  `ingested=17 failed=0`, `GET /documents` returned 17 active docs / 35 chunks.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_rag_parser_chunking.py tests/integration/test_document_ingestion.py -q` | 2 | collection errors (rag modules absent) | PASS (RED) | RED commit |
| Parser/chunking unit | `uv run pytest tests/unit/test_rag_parser_chunking.py -q` | 0 | 5 passed | PASS | `tests/unit/test_rag_parser_chunking.py` |
| Ingestion integration | `TEST_DATABASE_URL=... uv run pytest tests/integration/test_document_ingestion.py -q` | 0 | 8 passed (activate, dedupe+conflict, partial-embedding rollback, invalid format, stale revision, non-admin denied, documents API upload/list, corpus manifest) | PASS | `tests/integration/test_document_ingestion.py` |
| All integration | `TEST_DATABASE_URL=... uv run pytest -m integration -q` | 0 | 28 passed | PASS | — |
| Migration + seed (compose) | `docker compose exec -T api alembic upgrade head`; `... python -m retailops.rag.seed` | 0 | 0004 head; ingested=17 failed=0 | PASS | `migrations/versions/0004*`, `retailops/rag/seed.py` |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | 83 passed, 29 deselected | PASS | — |
| Types/lint/format/static | mypy strict; ruff check+format; `validate_plan.py` | 0 | clean | PASS | — |

### Failed attempts preserved

1. SQLAlchemy `checkfirst` + non-empty `public` schema: disposable test schemas
   silently reused public tables (17 seeded corpus rows visible), breaking
   isolation. Fixed with `checkfirst=False` after dropping the schema, plus
   extension creation and `,public` in search_path for the vector type —
   applied to all scoped integration fixtures.
2. A failed `CREATE TABLE ... VECTOR` on a DB without the extension crashed and
   recovered the PostgreSQL backend once (recovery mode observed); fixtures now
   create the extension explicitly before DDL.
3. Compose API initially crash-looped: `python-multipart` was missing at runtime
   (FastAPI form routes) — added as a runtime dependency; a documents-API
   integration test now covers upload/list paths (it also caught a frozen-dataclass
   `__dict__` serialization bug).

## Self-review

- **Correctness:** embedding happens before any write, so failures cannot leave
  partial revisions; activation retires the previous ACTIVE in the same
  transaction and the partial unique index is the backstop; stale revisions are
  refused in code. Duplicate ingest of identical bytes is a no-op dedupe.
- **Boundary:** parser bounds (2 MiB, UTF-8 strict, NUL rejection) precede all
  downstream work; document text is stored as data rows only — no instruction
  channel exists. Retrieval/ACL filtering at query time is M3.2.
- **Alternatives:** dimension-less pgvector column (profile changes create new
  revisions rather than fighting a fixed-dimension column); seed CLI + manifest
  over API-only seeding (reproducible operator path, also used in Compose smoke).
- **Unverified claims:** PDF ingestion (optional per spec, not implemented —
  parser is text/Markdown only and rejects binary garbage by construction);
  Turkish FTS tokenisation quality (measured in M3.2).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M3.1 VERIFIED at merge.
- Next: M3.2 (hybrid retrieval + Policy Agent) under the same directive/workflow.
