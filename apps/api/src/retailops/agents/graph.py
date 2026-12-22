"""Bounded LangGraph runtime (M2.2).

Supervisor plans via the structured planner; Inventory/Sales nodes are
deterministic adapters whose numbers come exclusively from typed tools and
pure domain calculations (never LLM arithmetic). Policy node is explicitly
unavailable until M3.2 and records that honestly. No node can reach a write
tool: the gateway allowlists deny it to every agent here.
"""

import re
from datetime import date, datetime, timedelta
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

from langgraph.graph import END, START, StateGraph

from retailops.application.budget import BudgetExceeded, RunBudget
from retailops.application.checkpoint_guard import CURRENT_GRAPH_VERSION
from retailops.application.evidence import tool_evidence
from retailops.application.planning import Planner
from retailops.domain.calculations import compute_coverage
from retailops.infrastructure.erp_client import HttpErpClient
from retailops.tools.gateway import ExecutionContext, ToolGateway, ToolResult

STORE_TIMEZONE = ZoneInfo("Europe/Istanbul")
GRAPH_VERSION = CURRENT_GRAPH_VERSION
_SKU_RE = re.compile(r"\bSKU-\d{4}\b")
_STORE_RE = re.compile(r"\b[A-Z]{3}-\d{3}\b")
_FROM_TO_RE = re.compile(
    r"from\s+([A-Z]{3}-\d{3})\s+to\s+([A-Z]{3}-\d{3})", re.IGNORECASE
)


class RunState(TypedDict, total=False):
    request_text: str
    actor_id: str
    role: str
    regions: tuple[str, ...]
    run_id: str
    trace_id: str
    status: str
    outcome: str | None
    intent: str | None
    steps: tuple[str, ...]
    step_index: int
    sku: str | None
    store_id: str | None
    source_store_id: str | None
    findings: list[dict[str, Any]]
    evidence_ids: list[str]
    evidence_records: list[dict[str, Any]]
    tool_calls: list[str]
    graph_version: str


def _extract_entities(text: str) -> dict[str, Any]:
    sku_match = _SKU_RE.search(text)
    transfer_match = _FROM_TO_RE.search(text)
    stores = _STORE_RE.findall(text)
    source = transfer_match.group(1).upper() if transfer_match else None
    target = transfer_match.group(2).upper() if transfer_match else None
    return {
        "sku": sku_match.group(0) if sku_match else None,
        "store_id": target or (stores[0] if stores else None),
        "source_store_id": source,
    }


def _window_end(as_of_raw: object) -> date:
    as_of = datetime.fromisoformat(str(as_of_raw).replace("Z", "+00:00"))
    return as_of.astimezone(STORE_TIMEZONE).date() - timedelta(days=1)


class _ToolCaller:
    def __init__(self, gateway: ToolGateway, budget: RunBudget) -> None:
        self._gateway = gateway
        self._budget = budget

    def __call__(
        self, *, agent: str, tool: str, arguments: dict[str, Any], state: RunState
    ) -> ToolResult:
        context = ExecutionContext(
            actor_id=state["actor_id"],
            role=state["role"],
            regions=frozenset(state["regions"]),
            run_id=state["run_id"],
            trace_id=state["trace_id"],
        )
        # TOOL-CONTRACT: reads get at most 2 total attempts on transient
        # errors; writes are never retried blindly here.
        is_write = tool == "create_transfer_request"
        attempts = 1 if is_write else 2
        result: ToolResult | None = None
        for _ in range(attempts):
            self._budget.record_tool_attempt()
            result = self._gateway.call(tool, arguments, context=context, agent=agent)
            if result.ok or result.error_code not in {
                "TIMEOUT",
                "UPSTREAM_UNAVAILABLE",
            }:
                break
        assert result is not None
        return result


def build_graph(
    *,
    gateway: ToolGateway,
    erp_client: HttpErpClient,
    planner: Planner,
    budget: RunBudget | None = None,
    checkpointer: Any = None,
    graph_version: str = GRAPH_VERSION,
) -> Any:
    """Compile the bounded graph; `checkpointer` is wired in M3.3 composition."""
    resolved_budget = budget or planner.budget
    caller = _ToolCaller(gateway, resolved_budget)

    def _failed(state: RunState, code: str, detail: str) -> dict[str, Any]:
        return {
            "status": "FAILED",
            "outcome": "failed",
            "findings": state.get("findings", [])
            + [{"type": "error", "code": code, "detail": detail}],
        }

    def supervisor(state: RunState) -> dict[str, Any]:
        try:
            resolved_budget.record_step()
            outcome = planner.plan(state["request_text"])
        except BudgetExceeded as exc:
            return _failed(state, "BUDGET_EXCEEDED", exc.detail)
        except Exception as exc:  # ProviderError / PlanValidationError / output errors
            return _failed(state, "PLANNER_FAILED", str(exc))
        entities = _extract_entities(state["request_text"])
        return {
            "status": "RUNNING",
            "intent": outcome.plan.intent,
            "steps": tuple(outcome.plan.steps),
            "step_index": 0,
            "graph_version": graph_version,
            **entities,
        }

    def _insufficient(state: RunState, detail: str) -> dict[str, Any]:
        return {
            "step_index": state.get("step_index", 0) + 1,
            "findings": state.get("findings", [])
            + [{"type": "insufficient_evidence", "detail": detail}],
        }

    def inventory_node(state: RunState) -> dict[str, Any]:
        try:
            resolved_budget.record_step()
        except BudgetExceeded as exc:
            return _failed(state, "BUDGET_EXCEEDED", exc.detail)
        sku, target = state.get("sku"), state.get("store_id")
        if not sku or not target:
            return _insufficient(
                state, "sku/store could not be determined from the request"
            )

        findings = list(state.get("findings", []))
        evidence: list[str] = list(state.get("evidence_ids", []))
        records = list(state.get("evidence_records", []))
        calls: list[str] = list(state.get("tool_calls", []))

        def collect(result: ToolResult) -> None:
            calls.append(result.tool)
            evidence.append(result.evidence_id)
            records.append(tool_evidence(result))

        target_inv = caller(
            agent="inventory",
            tool="get_store_inventory",
            arguments={"store_ids": [target], "sku": sku},
            state=state,
        )
        collect(target_inv)
        if not target_inv.ok or target_inv.data is None:
            findings.append(
                {
                    "type": "insufficient_evidence",
                    "detail": f"inventory unavailable: {target_inv.error_code}",
                    "evidence_ids": [target_inv.evidence_id],
                }
            )
            return {
                "step_index": state.get("step_index", 0) + 1,
                "findings": findings,
                "evidence_ids": evidence,
                "evidence_records": records,
                "tool_calls": calls,
            }

        inv_row = target_inv.data["rows"][0]
        window_end = _window_end(inv_row["as_of"])
        window_start = window_end - timedelta(days=6)
        sales = caller(
            agent="inventory",
            tool="get_sales_metrics",
            arguments={
                "store_ids": [target],
                "sku": sku,
                "start_date": window_start.isoformat(),
                "end_date": window_end.isoformat(),
            },
            state=state,
        )
        collect(sales)
        if not sales.ok or sales.data is None:
            findings.append(
                {
                    "type": "insufficient_evidence",
                    "detail": f"sales unavailable: {sales.error_code}",
                    "evidence_ids": [sales.evidence_id],
                }
            )
            return {
                "step_index": state.get("step_index", 0) + 1,
                "findings": findings,
                "evidence_ids": evidence,
                "evidence_records": records,
                "tool_calls": calls,
            }

        metrics = sales.data["stores"][0]
        if not metrics["complete"]:
            findings.append(
                {
                    "type": "insufficient_evidence",
                    "detail": "sales window incomplete",
                    "evidence_ids": [sales.evidence_id],
                }
            )
            return {
                "step_index": state.get("step_index", 0) + 1,
                "findings": findings,
                "evidence_ids": evidence,
                "evidence_records": records,
                "tool_calls": calls,
            }

        coverage = compute_coverage(
            int(inv_row["available_units"]), [int(d["units"]) for d in metrics["daily"]]
        )
        findings.append(
            {
                "type": "inventory_risk",
                "store_id": target,
                "sku": sku,
                "available_units": int(inv_row["available_units"]),
                "coverage_days": str(coverage.coverage_days)
                if coverage.coverage_days is not None
                else None,
                "coverage_status": coverage.status,
                "evidence_ids": [target_inv.evidence_id, sales.evidence_id],
            }
        )

        if state.get("intent") == "transfer":
            try:
                region_stores = [
                    s["store_id"]
                    for s in erp_client.list_stores()
                    if state["role"] == "admin" or str(s["region"]) in state["regions"]
                ]
            except Exception:
                region_stores = [target]
            candidates = [s for s in region_stores if s != target]
            if candidates:
                inv_all = caller(
                    agent="inventory",
                    tool="get_store_inventory",
                    arguments={"store_ids": candidates[:10], "sku": sku},
                    state=state,
                )
                collect(inv_all)
            best: dict[str, Any] | None = None
            for source_id in candidates:
                calc = caller(
                    agent="inventory",
                    tool="calculate_stock_transfer",
                    arguments={
                        "sku": sku,
                        "source_store_id": source_id,
                        "target_store_id": target,
                    },
                    state=state,
                )
                collect(calc)
                if (
                    calc.ok
                    and calc.data
                    and calc.data.get("outcome") == "recommend_transfer"
                ):
                    if best is None or (calc.data.get("suggested_quantity") or 0) > (
                        best.get("suggested_quantity") or 0
                    ):
                        best = {**calc.data, "evidence_ids": [calc.evidence_id]}
            if best is not None:
                findings.append({"type": "proposal_candidate", **best})

        return {
            "step_index": state.get("step_index", 0) + 1,
            "findings": findings,
            "evidence_ids": evidence,
            "evidence_records": records,
            "tool_calls": calls,
        }

    def sales_node(state: RunState) -> dict[str, Any]:
        try:
            resolved_budget.record_step()
        except BudgetExceeded as exc:
            return _failed(state, "BUDGET_EXCEEDED", exc.detail)
        sku, target = state.get("sku"), state.get("store_id")
        if not sku or not target:
            return _insufficient(
                state, "sku/store could not be determined from the request"
            )

        findings = list(state.get("findings", []))
        evidence = list(state.get("evidence_ids", []))
        records = list(state.get("evidence_records", []))
        calls = list(state.get("tool_calls", []))

        def collect(result: ToolResult) -> None:
            calls.append(result.tool)
            evidence.append(result.evidence_id)
            records.append(tool_evidence(result))

        inv = caller(
            agent="sales",
            tool="get_store_inventory",
            arguments={"store_ids": [target], "sku": sku},
            state=state,
        )
        collect(inv)
        if not inv.ok or inv.data is None:
            findings.append(
                {
                    "type": "insufficient_evidence",
                    "detail": f"inventory unavailable: {inv.error_code}",
                    "evidence_ids": [inv.evidence_id],
                }
            )
            return {
                "step_index": state.get("step_index", 0) + 1,
                "findings": findings,
                "evidence_ids": evidence,
                "evidence_records": records,
                "tool_calls": calls,
            }

        window_end = _window_end(inv.data["rows"][0]["as_of"])
        window_start = window_end - timedelta(days=6)
        comparison = caller(
            agent="sales",
            tool="compare_store_sales",
            arguments={
                "store_ids": [target],
                "sku": sku,
                "current_start": window_start.isoformat(),
                "current_end": window_end.isoformat(),
            },
            state=state,
        )
        collect(comparison)
        if not comparison.ok or comparison.data is None:
            findings.append(
                {
                    "type": "insufficient_evidence",
                    "detail": f"comparison unavailable: {comparison.error_code}",
                    "evidence_ids": [comparison.evidence_id],
                }
            )
            return {
                "step_index": state.get("step_index", 0) + 1,
                "findings": findings,
                "evidence_ids": evidence,
                "evidence_records": records,
                "tool_calls": calls,
            }

        stores = comparison.data["stores"][0]
        findings.append(
            {
                "type": "sales_decline",
                "store_id": target,
                "sku": sku,
                "current_units": stores["current_units"],
                "previous_units": stores["previous_units"],
                "relative_change": stores["relative_change"],
                "declined": stores["declined"],
                "complete": stores["complete"],
                "causal_claim": False,
                "interpretation": (
                    "Sales changed over equal complete periods; any association with "
                    "current availability is a hypothesis — causation is not established."
                ),
                "evidence_ids": [comparison.evidence_id],
            }
        )
        return {
            "step_index": state.get("step_index", 0) + 1,
            "findings": findings,
            "evidence_ids": evidence,
            "evidence_records": records,
            "tool_calls": calls,
        }

    def policy_node(state: RunState) -> dict[str, Any]:
        try:
            resolved_budget.record_step()
            result = caller(
                agent="policy",
                tool="search_company_policies",
                arguments={"query": state["request_text"][:500], "top_k": 5},
                state=state,
            )
        except BudgetExceeded as exc:
            return _failed(state, "BUDGET_EXCEEDED", exc.detail)
        findings = list(state.get("findings", []))
        if not result.ok or result.data is None:
            findings.append(
                {
                    "type": "policy_unavailable",
                    "detail": f"policy retrieval unavailable: {result.error_code}",
                    "evidence_ids": [result.evidence_id],
                }
            )
        elif result.data.get("abstained"):
            findings.append(
                {
                    "type": "policy_abstention",
                    "reason": result.data.get("abstain_reason") or "no_evidence",
                    "evidence_ids": [result.evidence_id],
                }
            )
        else:
            citations = result.data.get("citations", [])
            findings.append(
                {
                    "type": "policy_evidence",
                    "citations": citations,
                    "evidence_ids": [result.evidence_id],
                }
            )
            if state.get("intent") == "transfer":
                from retailops.policies.rules import (
                    PolicyRuleConfig,
                    evaluate_transfer_rules,
                )

                candidate = next(
                    (f for f in findings if f.get("type") == "proposal_candidate"),
                    None,
                )
                decision = evaluate_transfer_rules(
                    suggested_quantity=(
                        int(candidate["suggested_quantity"])
                        if candidate is not None
                        else None
                    ),
                    citations=citations,
                    rules=PolicyRuleConfig(),
                )
                findings.append(
                    {
                        "type": "policy_decision",
                        "decision": decision.decision,
                        "abstained": decision.abstained,
                        "reason_codes": list(decision.reason_codes),
                        "rule_version": decision.rule_version,
                        "citation_ids": [c.get("chunk_id") for c in citations],
                        "evidence_ids": [result.evidence_id],
                    }
                )
        return {
            "step_index": state.get("step_index", 0) + 1,
            "findings": findings,
            "evidence_ids": list(state.get("evidence_ids", [])) + [result.evidence_id],
            "evidence_records": list(state.get("evidence_records", []))
            + [tool_evidence(result)],
            "tool_calls": list(state.get("tool_calls", [])) + [result.tool],
        }

    def finalize(state: RunState) -> dict[str, Any]:
        if state.get("status") == "FAILED":
            return {"outcome": "failed"}
        successful = any(
            f.get("type")
            in {
                "inventory_risk",
                "sales_decline",
                "proposal_candidate",
                "policy_evidence",
            }
            for f in state.get("findings", [])
        )
        return {
            "status": "COMPLETED",
            "outcome": "completed" if successful else "insufficient_evidence",
        }

    def route_after_supervisor(state: RunState) -> str:
        if state.get("status") == "FAILED":
            return "finalize"
        steps = state.get("steps", ())
        return steps[0] if steps else "finalize"

    def route_after_agent(state: RunState) -> str:
        if state.get("status") == "FAILED":
            return "finalize"
        steps = state.get("steps", ())
        index = state.get("step_index", 0)
        return steps[index] if index < len(steps) else "finalize"

    graph = StateGraph(RunState)
    graph.add_node("supervisor", supervisor)
    graph.add_node("inventory", inventory_node)
    graph.add_node("sales", sales_node)
    graph.add_node("policy", policy_node)
    graph.add_node("finalize", finalize)
    graph.add_edge(START, "supervisor")
    step_router: dict[Any, str] = {
        "inventory": "inventory",
        "sales": "sales",
        "policy": "policy",
        "finalize": "finalize",
    }
    graph.add_conditional_edges("supervisor", route_after_supervisor, step_router)
    for node in ("inventory", "sales", "policy"):
        graph.add_conditional_edges(node, route_after_agent, step_router)
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)


def assert_checkpoint_compatible(values: Any, expected_version: str) -> None:
    """Refuse to resume a checkpoint written by an incompatible graph version."""
    from retailops.application.checkpoint_guard import (
        assert_checkpoint_compatible as _guard,
    )

    _guard(values, expected_version)


class CheckpointedGraph:
    """Context-manager wrapper: enters the saver, runs setup() once, compiles
    the graph with that saver, and delegates invoke/get_state. The saver
    context must stay open for the whole execution (worker composition)."""

    def __init__(self, saver_cm: Any, graph_factory: Any) -> None:
        self._saver_cm = saver_cm
        self._graph_factory = graph_factory
        self._graph: Any = None
        self._preentered_saver: Any = None

    @classmethod
    def from_saver(cls, saver: Any, graph_factory: Any) -> "CheckpointedGraph":
        """Wrap an already-entered, process-shared saver (setup runs once)."""
        obj = cls(None, graph_factory)
        obj._preentered_saver = saver
        return obj

    def __enter__(self) -> "CheckpointedGraph":
        if self._preentered_saver is not None:
            saver = self._preentered_saver
        else:
            saver = self._saver_cm.__enter__()
        # setup() runs DDL incl. CREATE INDEX CONCURRENTLY: running it once per
        # saver instance avoids concurrent-setup lock contention between tasks.
        if not getattr(saver, "_retailops_setup_done", False):
            saver.setup()
            saver._retailops_setup_done = True
        self._graph = self._graph_factory(saver)
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> Any:
        if self._preentered_saver is not None:
            return False
        return self._saver_cm.__exit__(exc_type, exc, tb)

    def invoke(self, input: Any, config: Any = None) -> Any:
        return self._graph.invoke(input, config=config)

    def get_state(self, config: Any) -> Any:
        return self._graph.get_state(config)
