# Reference register
Access checked 2026-12-07 for the first five references via public search. Others are official reference starting points to verify in M0. Record exact version/tag and applicable clauses when implementation is pinned. References are guidance, not certification or compliance claims.

- LangGraph fault tolerance: https://github.com/langchain-ai/docs/blob/main/src/oss/langgraph/fault-tolerance.mdx — replay and retries; design assumes at-least-once, not exactly-once execution.
- LangGraph interrupts: https://github.com/langchain-ai/docs/blob/main/src/oss/langgraph/interrupts.mdx — durable checkpoint and re-execution considerations.
- OWASP Agentic Applications 2026: https://genai.owasp.org/top-10-for-agentic-applications-2026/ — threat categories and mitigation guidance.
- OpenTelemetry GenAI conventions: https://github.com/open-telemetry/semantic-conventions-genai — instrument with pinned convention revision and document stability.
- pgvector: https://github.com/pgvector/pgvector — vector and full-text hybrid search.
- FastAPI: https://fastapi.tiangolo.com/ ; Pydantic: https://docs.pydantic.dev/ ; Python: https://docs.python.org/3/ ; uv: https://docs.astral.sh/uv/ ; SQLAlchemy: https://docs.sqlalchemy.org/ ; Celery: https://docs.celeryq.dev/ ; PostgreSQL: https://www.postgresql.org/docs/ ; Vue: https://vuejs.org/ ; pytest: https://docs.pytest.org/ — official framework conventions to verify against locked versions.
- RFC 9457 problem details: https://www.rfc-editor.org/rfc/rfc9457 ; JSON Schema 2020-12: https://json-schema.org/draft/2020-12 — contract references to verify.
- GitHub Actions security: https://docs.github.com/en/actions/security-for-github-actions — least privilege, immutable action pinning guidance.
