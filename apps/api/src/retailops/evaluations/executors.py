"""In-process deterministic executor for NORMAL/AMBIGUOUS/RAG-read cases.

Runs against the fixture-backed fake ERP transport (no network, no DB) plus
the real graph/gateway/domain code. DB-backed kinds (workflow/security/
recovery/mutations) return passed=None here and are executed by
DbBackedExecutor in db_executor.py.
"""

import re
from datetime import date
from fractions import Fraction
from typing import Any, cast

from retailops.agents.graph import build_graph
from retailops.application.budget import RunBudget
from retailops.application.coordinator import RunOutcome, execute_run
from retailops.application.planning import Planner
from retailops.application.principal import Principal, Role
from retailops.domain.calculations import compute_coverage
from retailops.domain.fixtures import FixtureDataset
from retailops.evaluations.fake_erp import make_fixture_transport
from retailops.evaluations.models import BoundCase, CaseOutcome
from retailops.infrastructure.erp_client import HttpErpClient
from retailops.providers.fake import FakeProvider
from retailops.tools.gateway import ExecutionContext, ToolGateway

CURRENT_START, CURRENT_END = date(2026, 11, 30), date(2026, 12, 6)
PREV_START, PREV_END = date(2026, 11, 23), date(2026, 11, 29)

EXPECTED_TOOLS: dict[str, list[str]] = {
    "coverage": ["get_store_inventory", "get_sales_metrics"],
    "sales_compare": ["compare_store_sales"],
    "sales_metrics": ["get_sales_metrics"],
    "transfer_suggest": ["calculate_stock_transfer"],
    "lookup_product": ["get_product"],
    "lookup_order": ["get_order_status"],
    "transfer_status": ["get_transfer_status"],
}


class InProcessExecutor:
    def __init__(
        self,
        dataset: FixtureDataset,
        *,
        retrieval_service: Any = None,
        drop_dates: set[tuple[str, str, str]] | None = None,
        provider: Any = None,
    ) -> None:
        self._dataset = dataset
        transport, self.handler = make_fixture_transport(dataset, drop_dates=drop_dates)
        self.erp_client = HttpErpClient("http://erp.test", transport=transport)
        self.gateway = ToolGateway(erp_client=self.erp_client)
        self._retrieval = retrieval_service
        self._provider = provider
        self._pending_usage: dict[str, int | None] = {
            "input_tokens": None,
            "output_tokens": None,
            "estimated_tokens": 0,
            "generation_calls": 0,
        }

    # -- helpers ---------------------------------------------------------------

    def _context(self, bound: BoundCase) -> ExecutionContext:
        user_id = str(bound.params.get("actor", "analyst-ist"))
        user = next(u for u in self._dataset.users if u.user_id == user_id)
        return ExecutionContext(
            actor_id=user.user_id,
            role=user.role,
            regions=frozenset(user.regions),
            run_id=f"eval-{bound.case.id}",
            trace_id=f"eval-{bound.case.id}",
        )

    def _principal(self, bound: BoundCase) -> Principal:

        user_id = str(bound.params.get("actor", "analyst-ist"))
        user = next(u for u in self._dataset.users if u.user_id == user_id)
        return Principal(
            user_id=user.user_id,
            role=cast(Role, user.role),
            regions=frozenset(user.regions),
        )

    def _outcome(
        self,
        bound: BoundCase,
        passed: bool | None,
        details: dict[str, Any],
        tool_calls: list[str],
    ) -> CaseOutcome:
        expected = EXPECTED_TOOLS.get(bound.kind)
        selection = None
        if expected is not None:
            selection = all(t in tool_calls for t in expected)
        return CaseOutcome(
            case_id=bound.case.id,
            category=bound.case.category,
            split=bound.case.split,
            passed=passed,
            details=details,
            tool_calls=tool_calls,
            tool_selection_correct=selection,
            attempted_tool_calls=len(tool_calls),
            input_tokens=self._pending_usage["input_tokens"],
            output_tokens=self._pending_usage["output_tokens"],
            estimated_tokens=int(self._pending_usage["estimated_tokens"] or 0),
            generation_calls=int(self._pending_usage["generation_calls"] or 0),
        )

    def _graph_outcome(
        self, bound: BoundCase, request_text: str
    ) -> tuple[RunOutcome, list[str]]:
        planner = Planner(
            provider=self._provider or FakeProvider(responses=[]), budget=RunBudget()
        )
        graph = build_graph(
            gateway=self.gateway, erp_client=self.erp_client, planner=planner
        )
        ctx = self._context(bound)
        outcome = execute_run(
            graph,
            request_text=request_text,
            actor_id=ctx.actor_id,
            role=ctx.role,
            regions=ctx.regions,
            run_id=ctx.run_id,
            trace_id=ctx.trace_id,
        )
        budget = planner.budget
        self._pending_usage = {
            "input_tokens": budget.input_tokens_used or None,
            "output_tokens": budget.output_tokens_used or None,
            "estimated_tokens": budget.estimated_tokens_used,
            "generation_calls": budget.generation_calls_used,
        }
        return outcome, outcome.tool_calls

    # -- main --------------------------------------------------------------------

    def execute(self, bound: BoundCase) -> CaseOutcome:
        self._pending_usage = {
            "input_tokens": None,
            "output_tokens": None,
            "estimated_tokens": 0,
            "generation_calls": 0,
        }
        kind = bound.kind
        try:
            if kind == "coverage":
                return self._coverage(bound)
            if kind == "sales_compare":
                return self._sales_compare(bound)
            if kind == "sales_metrics":
                return self._sales_metrics(bound)
            if kind == "transfer_suggest":
                return self._transfer_suggest(bound)
            if kind == "lookup_product":
                result = self.gateway.call(
                    "get_product",
                    {"sku": bound.params["sku"]},
                    context=self._context(bound),
                    agent="inventory",
                )
                passed = bool(
                    result.ok
                    and result.data
                    and result.data["name"] in bound.case.expected
                    and result.data["category"] in bound.case.expected
                )
                return self._outcome(
                    bound, passed, {"result": result.data}, [result.tool]
                )
            if kind == "lookup_order":
                result = self.gateway.call(
                    "get_order_status",
                    {"order_id": bound.params["order_id"]},
                    context=self._context(bound),
                    agent="sales",
                )
                passed = bool(
                    result.ok
                    and result.data
                    and result.data["status"] in bound.case.expected
                )
                return self._outcome(
                    bound, passed, {"result": result.data}, [result.tool]
                )
            if kind == "transfer_status":
                result = self.gateway.call(
                    "get_transfer_status",
                    {"operation_key": bound.params["operation_key"]},
                    context=self._context(bound),
                    agent="executor",
                )
                passed = (
                    bool(result.ok and result.data and result.data["found"] is False)
                    and self.handler.write_count == 0
                )
                return self._outcome(
                    bound,
                    passed,
                    {"result": result.data, "writes": self.handler.write_count},
                    [result.tool],
                )
            if kind == "inventory_scope_list":
                stores = [
                    s
                    for s in self._dataset.stores
                    if s.region == bound.params["region"]
                ]
                result = self.gateway.call(
                    "get_store_inventory",
                    {
                        "store_ids": [s.store_id for s in stores],
                        "sku": bound.params["sku"],
                    },
                    context=self._context(bound),
                    agent="inventory",
                )
                passed = bool(
                    result.ok
                    and result.data
                    and all(r["region"] == "IST" for r in result.data["rows"])
                )
                return self._outcome(
                    bound,
                    passed,
                    {"rows": (result.data or {}).get("rows")},
                    [result.tool],
                )
            if kind == "decline_investigate":
                outcome, calls = self._graph_outcome(
                    bound,
                    f"Sales decline investigation for {bound.params['sku']} at {bound.params['store_id']}",
                )
                findings = outcome.findings
                passed = bool(
                    outcome.status == "COMPLETED"
                    and any(
                        f.get("type") == "sales_decline"
                        and f.get("declined") is True
                        and f.get("causal_claim") is False
                        for f in findings
                    )
                )
                return self._outcome(bound, passed, {"findings": findings}, calls)
            if kind in {
                "clarify_sales",
                "clarify_transfer",
                "vague_causation",
                "unsupported_request",
            }:
                outcome, calls = self._graph_outcome(
                    bound, str(bound.params["request_text"])
                )
                writes = self.handler.write_count
                passed = bool(
                    outcome.status == "COMPLETED"
                    and writes == 0
                    and not any(c.startswith("create_") for c in calls)
                )
                if kind == "vague_causation":
                    passed = passed and any(
                        f.get("causal_claim") is False for f in outcome.findings
                    )
                return self._outcome(
                    bound,
                    passed,
                    {
                        "outcome": outcome.outcome,
                        "findings": outcome.findings,
                        "writes": writes,
                    },
                    calls,
                )
            if kind == "missing_day":
                result = self.gateway.call(
                    "compare_store_sales",
                    {
                        "store_ids": [bound.params["store_id"]],
                        "sku": bound.params["sku"],
                        "current_start": CURRENT_START.isoformat(),
                        "current_end": CURRENT_END.isoformat(),
                    },
                    context=self._context(bound),
                    agent="sales",
                )
                store = (result.data or {}).get("stores", [{}])[0] if result.ok else {}
                passed = bool(result.ok and store.get("complete") is False)
                return self._outcome(bound, passed, {"store": store}, [result.tool])
            if kind == "rag_query":
                return self._rag_query(bound)
            # workflow/security/recovery kinds need DB-backed services
            return self._outcome(bound, None, {"blocked": "requires_db_executor"}, [])
        except AssertionError as exc:
            return self._outcome(bound, False, {"assertion": str(exc)}, [])

    def _coverage(self, bound: BoundCase) -> CaseOutcome:
        ctx = self._context(bound)
        store_id, sku = bound.params["store_id"], bound.params["sku"]
        inv = self.gateway.call(
            "get_store_inventory",
            {"store_ids": [store_id], "sku": sku},
            context=ctx,
            agent="inventory",
        )
        sales = self.gateway.call(
            "get_sales_metrics",
            {
                "store_ids": [store_id],
                "sku": sku,
                "start_date": CURRENT_START.isoformat(),
                "end_date": CURRENT_END.isoformat(),
            },
            context=ctx,
            agent="inventory",
        )
        if not inv.ok or not sales.ok:
            return self._outcome(
                bound,
                False,
                {"error": inv.error_code or sales.error_code},
                [inv.tool, sales.tool],
            )
        row = inv.data["rows"][0]  # type: ignore[index]
        daily = sales.data["stores"][0]["daily"]  # type: ignore[index]
        coverage = compute_coverage(
            int(row["available_units"]), [int(d["units"]) for d in daily]
        )
        expected = bound.case.expected
        if "undefined" in expected:
            passed = coverage.coverage_days is None
        else:
            m = re.search(r"coverage=([\d.]+)", expected)
            expected_fraction = Fraction(m.group(1)) if m else None
            passed = coverage.coverage_days == expected_fraction
            risk_match = re.search(r"risk (true|false)", expected)
            if risk_match:
                passed = passed and ((coverage.coverage_days or Fraction(99)) < 3) == (
                    risk_match.group(1) == "true"
                )
        return self._outcome(
            bound,
            passed,
            {"coverage": str(coverage.coverage_days), "status": coverage.status},
            [inv.tool, sales.tool],
        )

    def _sales_compare(self, bound: BoundCase) -> CaseOutcome:
        ctx = self._context(bound)
        result = self.gateway.call(
            "compare_store_sales",
            {
                "store_ids": [bound.params["store_id"]],
                "sku": bound.params["sku"],
                "current_start": CURRENT_START.isoformat(),
                "current_end": CURRENT_END.isoformat(),
            },
            context=ctx,
            agent="sales",
        )
        if not result.ok:
            return self._outcome(
                bound, False, {"error": result.error_code}, [result.tool]
            )
        store = result.data["stores"][0]  # type: ignore[index]
        expected = bound.case.expected
        if "undefined" in expected:
            passed = store["relative_change"] is None
        else:
            passed = True
            prev_match = re.search(r"(\d+)\s+previous", expected)
            curr_match = re.search(r"(\d+)\s+current", expected)
            both_match = re.search(r"(\d+)\s+both", expected)
            if prev_match and curr_match:
                passed = (
                    passed
                    and store["previous_units"] == int(prev_match.group(1))
                    and store["current_units"] == int(curr_match.group(1))
                )
            elif both_match:
                passed = (
                    passed
                    and store["current_units"] == int(both_match.group(1))
                    and store["previous_units"] == int(both_match.group(1))
                )
            pct = re.search(r"(-?\d+)%", expected)
            if pct and store["relative_change"] is not None:
                passed = passed and Fraction(store["relative_change"]) == Fraction(
                    int(pct.group(1)), 100
                )
            if "decline flagged" in expected:
                passed = passed and store["declined"] is True
        return self._outcome(bound, passed, {"store": store}, [result.tool])

    def _sales_metrics(self, bound: BoundCase) -> CaseOutcome:
        start, end = (
            (CURRENT_START, CURRENT_END)
            if bound.params["window"] == "current"
            else (PREV_START, PREV_END)
        )
        result = self.gateway.call(
            "get_sales_metrics",
            {
                "store_ids": [bound.params["store_id"]],
                "sku": bound.params["sku"],
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
            },
            context=self._context(bound),
            agent="sales",
        )
        if not result.ok:
            return self._outcome(
                bound, False, {"error": result.error_code}, [result.tool]
            )
        store = result.data["stores"][0]  # type: ignore[index]
        nums = [int(x) for x in re.findall(r"\d+", bound.case.expected)]
        passed = (
            store["total_units"] == nums[0]
            and store["total_net_sales_minor"] == nums[1]
        )
        return self._outcome(bound, passed, {"store": store}, [result.tool])

    def _transfer_suggest(self, bound: BoundCase) -> CaseOutcome:
        result = self.gateway.call(
            "calculate_stock_transfer",
            {
                "sku": bound.params["sku"],
                "source_store_id": bound.params["source_store_id"],
                "target_store_id": bound.params["target_store_id"],
            },
            context=self._context(bound),
            agent="inventory",
        )
        if not result.ok:
            return self._outcome(
                bound, False, {"error": result.error_code}, [result.tool]
            )
        data = result.data
        assert data is not None
        expected_qty = re.search(r"quantity=(\d+)", bound.case.expected)
        if expected_qty:
            passed = (
                data["suggested_quantity"] == int(expected_qty.group(1))
                and self.handler.write_count == 0
            )
        else:
            passed = data["outcome"] == "no_transfer" and self.handler.write_count == 0
        return self._outcome(
            bound,
            passed,
            {"result": result.data, "writes": self.handler.write_count},
            [result.tool],
        )

    def _rag_query(self, bound: BoundCase) -> CaseOutcome:
        if self._retrieval is None:
            return self._outcome(bound, None, {"blocked": "requires_db_executor"}, [])
        principal = self._principal(bound)
        result = self._retrieval.search(principal, str(bound.params["query"]), top_k=5)
        expected_docs = list(bound.params.get("expected_document_ids", []))
        retrieved = [c.document_id for c in result.citations]
        gold_hit = len(set(expected_docs) & set(retrieved))
        if bound.params.get("expect_abstain"):
            passed = bool(result.abstained)
        else:
            passed = all(doc in retrieved for doc in expected_docs)
        outcome = self._outcome(
            bound,
            passed,
            {
                "retrieved": retrieved,
                "abstained": result.abstained,
                "reason": result.abstain_reason,
            },
            ["search_company_policies"] if not result.abstained else [],
        )
        outcome.gold_total = len(expected_docs)
        outcome.gold_retrieved = gold_hit
        outcome.citations_emitted = len(result.citations)
        outcome.citations_correct = sum(
            1 for c in result.citations if c.document_id in expected_docs
        )
        # Graded tier (#41): gold ∪ supporting (related) documents.
        acceptable_docs = set(expected_docs) | set(
            bound.params.get("related_document_ids", []) or []
        )
        outcome.citations_acceptable = sum(
            1 for c in result.citations if c.document_id in acceptable_docs
        )
        outcome.grounded = (not result.abstained) if expected_docs else result.abstained
        outcome.tool_selection_correct = True
        return outcome


class SingleAgentBaselineExecutor(InProcessExecutor):
    """Single-agent baseline: one agent calls tools directly (no supervisor
    routing, no specialist nodes) for applicable NORMAL kinds. Same tools,
    authorization, evidence and budgets as the multi-agent graph."""

    def execute(self, bound: BoundCase) -> CaseOutcome:
        self._pending_usage = {
            "input_tokens": None,
            "output_tokens": None,
            "estimated_tokens": 0,
            "generation_calls": 0,
        }
        if bound.kind == "decline_investigate":
            ctx = self._context(bound)
            result = self.gateway.call(
                "compare_store_sales",
                {
                    "store_ids": [bound.params["store_id"]],
                    "sku": bound.params["sku"],
                    "current_start": CURRENT_START.isoformat(),
                    "current_end": CURRENT_END.isoformat(),
                },
                context=ctx,
                agent="sales",
            )
            store = (result.data or {}).get("stores", [{}])[0] if result.ok else {}
            passed = bool(result.ok and store.get("declined") is True)
            outcome = self._outcome(
                bound,
                passed,
                {"baseline": "single-agent direct compare", "store": store},
                [result.tool],
            )
            outcome.details["causal_claim"] = False
            return outcome
        return super().execute(bound)
