# Threat-to-test map (THREAT-MODEL T01-T12)

Each threat lists the primary automated evidence. Run the referenced files
with `uv run pytest <file> -q` (integration tests marked as such need
TEST_DATABASE_URL against the Compose PostgreSQL).

| ID | Threat | Primary evidence |
|---|---|---|
| T01 | Prompt injection via documents/tool results | tests/unit/test_agent_graph.py tests/integration/test_hybrid_retrieval.py |
| T02 | Identity/scope escalation | tests/integration/test_scoped_runs_api.py tests/integration/test_adversarial_controls.py tests/unit/test_tool_gateway.py |
| T03 | Excess agency (unknown tool, budgets) | tests/unit/test_tool_gateway.py tests/unit/test_plan_validator.py |
| T04 | Approval bypass/replay | tests/integration/test_approvals.py |
| T05 | Duplicate external action | tests/integration/test_idempotent_executor.py |
| T06 | Stale policy or inventory | tests/integration/test_idempotent_executor.py tests/integration/test_approvals.py |
| T07 | Memory poisoning | tests/integration/test_checkpoint_memory.py |
| T08 | Data leakage / secrets in logs | tests/unit/test_redaction.py |
| T09 | Denial of service (rate/size/budget limits) | tests/unit/test_rate_limit.py tests/unit/test_rag_parser_chunking.py tests/unit/test_plan_validator.py |
| T10 | Supply-chain compromise (pinning, lockfile, SBOM) | tests/unit/test_threat_map.py |
| T11 | Lost dispatch / stale worker | tests/integration/test_durable_dispatch.py tests/integration/test_adversarial_controls.py |
| T12 | Malicious admin / policy tampering | tests/integration/test_adversarial_controls.py tests/integration/test_document_ingestion.py |

Residual risks: T10 image/dependency scanning and SBOM are release gates
(M6.2); T12 privileged-admin residual risk is documented in THREAT-MODEL
(activation/ingestion are admin-only, approval is manager-only with no
admin bypass).
