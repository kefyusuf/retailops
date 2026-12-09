# Work unit evidence — M2.2 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M2.2 — Inventory and sales graph (M2)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #9, branch `m2.2-agent-graph`, RED then GREEN commits, PR merge.
- Base commit: `7164254` (M2.1 merge).
- Approved contracts: AGENT-CONTRACT routes/allowlist/budgets, VERIFICATION-CONTRACT
  (read-only abstention = COMPLETED/insufficient_evidence), ADR-002.
- Scope: `langgraph` dependency; ERP `GET /erp/stores` + client `list_stores()`;
  `retailops/agents/graph.py` (supervisor/inventory/sales/policy-unavailable/
  finalize, step-index routing over the validated plan sequence);
  `retailops/application/coordinator.py` (execute_run, BudgetExceeded → FAILED).
  No persistence/dispatch yet (M2.3), no checkpointer (M3.3, thread_id already run_id).
- RED: agent graph tests failed at collection (`retailops.agents` absent), exit 2.
- GREEN: 6 graph tests passed — UC-01 inventory risk (coverage "1/2",
  below_threshold, evidence ids, no write calls), UC-02 sales decline
  (relative "-1/2", causal_claim=false), missing-SKU abstention, policy-only
  unavailable, transfer candidate quantity 26 without any create call,
  tool-budget exhaustion → FAILED.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_agent_graph.py -q` | 2 | collection error (agents absent) | PASS (RED) | RED commit |
| Graph tests | same after implementation | 0 | 6 passed | PASS | `tests/unit/test_agent_graph.py` |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | 78 passed, 15 deselected | PASS | — |
| Types/lint/format | mypy strict (38 files), ruff check/format | 0 | clean | PASS | — |
| Static plan | `python scripts/validate_plan.py` | 0 | PASS | PASS | — |

### Failed attempts preserved

- Mypy strict initially flagged the unannotated `build_graph` return and the
  conditional-edge mapping type; annotated without behaviour change.
- Budget exhaustion surfaced as an exception escaping `invoke` in the first
  design iteration; the coordinator now converts it to a terminal FAILED
  outcome (covered by test).

## Self-review

- **Correctness:** numbers in findings come only from gateway tool data through
  pure domain functions; LangGraph routing executes exactly the validated plan
  sequence (step-index router), supervisor is the only generation call in the
  fake-provider path, and every tool call is budget-reserved.
- **Boundary:** no direct ERP access from nodes except the documented store
  directory read (`list_stores`) used to enumerate in-scope candidates; all
  business reads go through the gateway allowlists. Policy node is explicitly
  unavailable (M3.2) — not faked.
- **Error paths:** planner/budget failures → FAILED with reason finding;
  missing entities/tool failures → COMPLETED abstention
  (insufficient_evidence), matching VERIFICATION-CONTRACT.
- **Alternatives:** deterministic agent nodes + LLM supervisor plan (chosen for
  M2 reproducibility; live-model drafting of findings is measured against this
  baseline in M5, per ADR-002/008); entity extraction by regex over the request
  (documented seam — structured extraction by the model remains possible behind
  the same ports without changing number provenance).
- **Unverified claims:** checkpoint restart (M3.3), async execution (M2.3),
  live-provider plan quality (M5.3).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M2.2 VERIFIED at merge.
- Next: M2.3 (durable dispatch + Celery + SSE) under the same directive/workflow.
