"""Run coordinator: invoke the bounded graph for one run (M2.2).

The coordinator owns no business logic: it builds the initial state from the
server-side principal and returns a typed outcome. Persistence, dispatch and
leases arrive in M2.3; checkpointing in M3.3 (thread_id already = run_id).
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class RunOutcome:
    status: str
    outcome: str
    findings: list[dict[str, Any]]
    evidence_ids: list[str]
    tool_calls: list[str]
    state: dict[str, Any]
    # Sanitized tool results behind the findings, ready to be stored.
    evidence_records: list[dict[str, Any]] = field(default_factory=list)


def execute_run(
    graph: Any,
    *,
    request_text: str,
    actor_id: str,
    role: str,
    regions: frozenset[str],
    run_id: str,
    trace_id: str,
) -> RunOutcome:
    initial: dict[str, Any] = {
        "request_text": request_text,
        "actor_id": actor_id,
        "role": role,
        "regions": tuple(sorted(regions)),
        "run_id": run_id,
        "trace_id": trace_id,
        "status": "RUNNING",
        "outcome": None,
        "intent": None,
        "steps": (),
        "step_index": 0,
        "sku": None,
        "store_id": None,
        "source_store_id": None,
        "findings": [],
        "evidence_ids": [],
        "evidence_records": [],
        "tool_calls": [],
    }
    from retailops.application.budget import BudgetExceeded

    try:
        final = graph.invoke(initial, config={"configurable": {"thread_id": run_id}})
    except BudgetExceeded as exc:
        return RunOutcome(
            status="FAILED",
            outcome="failed",
            findings=[
                {"type": "error", "code": "BUDGET_EXCEEDED", "detail": exc.detail}
            ],
            evidence_ids=[],
            tool_calls=[],
            state={**initial, "status": "FAILED", "outcome": "failed"},
        )
    status = str(final.get("status", "FAILED"))
    outcome = str(
        final.get("outcome")
        or ("failed" if status == "FAILED" else "insufficient_evidence")
    )
    return RunOutcome(
        status=status,
        outcome=outcome,
        findings=list(final.get("findings", [])),
        evidence_ids=list(final.get("evidence_ids", [])),
        tool_calls=list(final.get("tool_calls", [])),
        state=dict(final),
        evidence_records=list(final.get("evidence_records", [])),
    )
