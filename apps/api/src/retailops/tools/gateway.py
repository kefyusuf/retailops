"""Static typed tool gateway (TOOL-CONTRACT).

The registry is fixed in code — no dynamic registration, no model-supplied tool
names beyond the registry keys, no model-supplied execution context. Every call
validates strict arguments, enforces the per-agent allowlist and store scope
(from the server-side ExecutionContext), caps result size, and returns an
evidence-ready typed result (argument digest, evidence id, latency).
"""

import hashlib
import json
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, is_dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, TypeVar, cast
from zoneinfo import ZoneInfo

import httpx
from opentelemetry import trace
from pydantic import BaseModel, ValidationError

from retailops.application.canonical import digest_payload
from retailops.domain.calculations import (
    StoreStock,
    calculate_transfer,
    compare_sales,
)
from retailops.domain.models import InventorySnapshot, Store
from retailops.infrastructure.erp_client import ErpError, HttpErpClient
from retailops.tools import contracts as c
from retailops.tools.errors import (
    CONFLICT,
    INVALID_ARGUMENT,
    NOT_FOUND,
    RESULT_TOO_LARGE,
    TIMEOUT,
    TOOL_DISABLED,
    UNAUTHORIZED,
    UNKNOWN_TOOL,
    UPSTREAM_UNAVAILABLE,
    ToolFailure,
)

MAX_RESULT_BYTES = 32 * 1024
MAX_RESULT_ROWS = 100
STORE_TIMEZONE = ZoneInfo("Europe/Istanbul")

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class ExecutionContext:
    actor_id: str
    role: str
    regions: frozenset[str]
    run_id: str
    trace_id: str

    def allows_region(self, region: str) -> bool:
        return self.role == "admin" or region in self.regions


@dataclass(frozen=True, slots=True)
class ToolResult:
    tool: str
    tool_version: str
    ok: bool
    data: dict[str, Any] | None
    error_code: str | None
    error_detail: str | None
    retryable: bool
    evidence_id: str
    arguments: dict[str, Any]
    argument_digest: str
    observed_at: datetime
    latency_ms: int


@dataclass(frozen=True, slots=True)
class _Spec:
    args_model: type[BaseModel]
    handler: Callable[..., BaseModel] | None
    allowed_agents: frozenset[str]
    write: bool = False


class ToolGateway:
    def __init__(
        self,
        erp_client: HttpErpClient,
        *,
        clock: Callable[[], datetime] | None = None,
        allow_write_tools: bool = False,
        policy_retriever: Callable[..., Any] | None = None,
        tracer: Any = None,
    ) -> None:
        self._erp = erp_client
        self._clock = clock or (lambda: datetime.now(UTC))
        self._allow_write = allow_write_tools
        self._policy_retriever = policy_retriever
        self._tracer = tracer or trace.get_tracer(__name__)
        self._registry: dict[str, _Spec] = {
            "get_product": _Spec(
                c.GetProductArgs, self._get_product, frozenset({"inventory", "sales"})
            ),
            "get_store_inventory": _Spec(
                c.GetStoreInventoryArgs,
                self._get_inventory,
                frozenset({"inventory", "sales"}),
            ),
            "get_sales_metrics": _Spec(
                c.GetSalesMetricsArgs,
                self._get_sales_metrics,
                frozenset({"inventory", "sales"}),
            ),
            "compare_store_sales": _Spec(
                c.CompareStoreSalesArgs, self._compare_sales, frozenset({"sales"})
            ),
            "get_order_status": _Spec(
                c.GetOrderStatusArgs, self._get_order, frozenset({"sales"})
            ),
            "search_company_policies": _Spec(
                c.SearchCompanyPoliciesArgs,
                self._search_policies,
                frozenset({"policy"}),
            ),
            "calculate_stock_transfer": _Spec(
                c.CalculateStockTransferArgs,
                self._calculate_transfer,
                frozenset({"inventory"}),
            ),
            "create_transfer_request": _Spec(
                c.CreateTransferRequestArgs,
                self._create_transfer,
                frozenset({"executor"}),
                write=True,
            ),
            "get_transfer_status": _Spec(
                c.GetTransferStatusArgs, self._transfer_status, frozenset({"executor"})
            ),
        }

    # -- public entry point ---------------------------------------------------

    def call(
        self,
        tool_name: str,
        arguments: Mapping[str, Any],
        *,
        context: ExecutionContext,
        agent: str,
    ) -> ToolResult:
        with self._tracer.start_as_current_span(
            f"tool.{tool_name}",
            attributes={
                "retailops.tool.name": tool_name,
                "retailops.agent": agent,
                "retailops.run_id": context.run_id,
            },
        ) as span:
            result = self._call_inner(
                tool_name, arguments, context=context, agent=agent
            )
            span.set_attribute("retailops.tool.ok", result.ok)
            span.set_attribute("retailops.tool.latency_ms", result.latency_ms)
            if result.error_code:
                span.set_attribute("retailops.tool.error_code", result.error_code)
            return result

    def _call_inner(
        self,
        tool_name: str,
        arguments: Mapping[str, Any],
        *,
        context: ExecutionContext,
        agent: str,
    ) -> ToolResult:
        started = time.perf_counter()
        observed_at = self._clock()
        try:
            digest = digest_payload(dict(arguments))
        except ValueError:
            digest = hashlib.sha256(str(arguments).encode()).hexdigest()
        evidence_id = f"ev_{uuid.uuid4().hex}"

        def failure(code: str, detail: str, retryable: bool = False) -> ToolResult:
            return ToolResult(
                tool=tool_name,
                tool_version="1",
                ok=False,
                data=None,
                error_code=code,
                error_detail=detail,
                retryable=retryable,
                evidence_id=evidence_id,
                arguments=dict(arguments),
                argument_digest=digest,
                observed_at=observed_at,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )

        spec = self._registry.get(tool_name)
        if spec is None:
            return failure(UNKNOWN_TOOL, f"unknown tool: {tool_name}")
        if agent not in spec.allowed_agents:
            return failure(UNAUTHORIZED, f"agent '{agent}' may not call {tool_name}")
        if spec.write and not self._allow_write:
            return failure(
                TOOL_DISABLED, f"write tool {tool_name} is disabled until M4"
            )
        try:
            args = spec.args_model.model_validate(dict(arguments))
        except ValidationError as exc:
            first = exc.errors()[0]
            loc = ".".join(str(p) for p in first["loc"])
            return failure(INVALID_ARGUMENT, f"{loc}: {first['msg']}")
        try:
            assert spec.handler is not None
            output = spec.handler(args, context)
        except ToolFailure as exc:
            return failure(exc.code, exc.detail, exc.retryable)
        except httpx.TimeoutException:
            return failure(TIMEOUT, "ERP upstream timeout", retryable=True)
        except httpx.HTTPError:
            return failure(
                UPSTREAM_UNAVAILABLE, "ERP transport failure", retryable=True
            )
        except ErpError as exc:
            return failure(
                self._map_erp_code(exc),
                exc.detail or exc.code,
                retryable=exc.status_code >= 500,
            )

        data = output.model_dump(mode="json")
        if self._too_large(data):
            return failure(RESULT_TOO_LARGE, "tool result exceeds size/row caps")
        return ToolResult(
            tool=tool_name,
            tool_version="1",
            ok=True,
            data=data,
            error_code=None,
            error_detail=None,
            retryable=False,
            evidence_id=evidence_id,
            arguments=dict(arguments),
            argument_digest=digest,
            observed_at=observed_at,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    @staticmethod
    def _map_erp_code(exc: ErpError) -> str:
        if exc.code in {NOT_FOUND, CONFLICT, INVALID_ARGUMENT}:
            return exc.code
        if exc.status_code == 404:
            return NOT_FOUND
        if exc.status_code == 409:
            return CONFLICT
        if exc.status_code == 422:
            return INVALID_ARGUMENT
        return UPSTREAM_UNAVAILABLE

    @staticmethod
    def _too_large(data: Any) -> bool:
        if len(json.dumps(data, ensure_ascii=False).encode()) > MAX_RESULT_BYTES:
            return True

        def has_big_list(value: Any) -> bool:
            if isinstance(value, list):
                return len(value) > MAX_RESULT_ROWS or any(
                    has_big_list(v) for v in value
                )
            if isinstance(value, dict):
                return any(has_big_list(v) for v in value.values())
            return False

        return has_big_list(data)

    # -- scope helpers ---------------------------------------------------------

    def _require_store_in_scope(
        self, store_id: str, context: ExecutionContext
    ) -> dict[str, Any]:
        store = self._erp.get_store(store_id)
        if not context.allows_region(str(store["region"])):
            raise ToolFailure(
                UNAUTHORIZED, f"store {store_id} is outside the actor's regions"
            )
        return store

    # -- handlers ---------------------------------------------------------------

    def _get_product(
        self, args: c.GetProductArgs, context: ExecutionContext
    ) -> c.ProductResult:
        return c.ProductResult(**self._erp.get_product(args.sku))

    def _get_inventory(
        self, args: c.GetStoreInventoryArgs, context: ExecutionContext
    ) -> c.InventoryResult:
        rows = self._erp.list_inventory(args.sku, args.store_ids)
        by_store = {r["store_id"]: r for r in rows}
        for store_id in args.store_ids:
            row = by_store.get(store_id)
            if row is None:
                raise ToolFailure(NOT_FOUND, f"no inventory for {store_id}/{args.sku}")
            if not context.allows_region(str(row["region"])):
                raise ToolFailure(
                    UNAUTHORIZED, f"store {store_id} is outside the actor's regions"
                )
        ordered = [by_store[s] for s in args.store_ids]
        return c.InventoryResult(rows=[c.InventoryRowOut(**r) for r in ordered])

    def _sales_for(
        self, store_id: str, sku: str | None, start: date, end: date
    ) -> list[dict[str, Any]]:
        return self._erp.list_sales(store_id, start.isoformat(), end.isoformat(), sku)

    def _store_metrics(
        self, store_id: str, sku: str | None, start: date, end: date
    ) -> c.StoreSalesMetrics:
        rows = self._sales_for(store_id, sku, start, end)
        daily_map: dict[date, tuple[int, int]] = {}
        for r in rows:
            day = date.fromisoformat(str(r["business_date"]))
            units, minor = daily_map.get(day, (0, 0))
            daily_map[day] = (
                units + int(r["units"]),
                minor + int(r["net_sales_minor"]),
            )
        expected = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        missing = [d for d in expected if d not in daily_map]
        return c.StoreSalesMetrics(
            store_id=store_id,
            sku=sku,
            start_date=start,
            end_date=end,
            total_units=sum(u for u, _ in daily_map.values()),
            total_net_sales_minor=sum(m for _, m in daily_map.values()),
            complete=not missing,
            missing_dates=missing,
            daily=[
                c.DailyTotal(
                    business_date=d,
                    units=daily_map[d][0],
                    net_sales_minor=daily_map[d][1],
                )
                for d in sorted(daily_map)
            ],
        )

    def _get_sales_metrics(
        self, args: c.GetSalesMetricsArgs, context: ExecutionContext
    ) -> c.SalesMetricsResult:
        if args.end_date < args.start_date:
            raise ToolFailure(INVALID_ARGUMENT, "end_date must be >= start_date")
        if (args.end_date - args.start_date).days > 90:
            raise ToolFailure(INVALID_ARGUMENT, "window exceeds 90 days")
        stores = []
        for store_id in args.store_ids:
            self._require_store_in_scope(store_id, context)
            stores.append(
                self._store_metrics(store_id, args.sku, args.start_date, args.end_date)
            )
        return c.SalesMetricsResult(stores=stores)

    def _compare_sales(
        self, args: c.CompareStoreSalesArgs, context: ExecutionContext
    ) -> c.ComparisonResult:
        length = (args.current_end - args.current_start).days + 1
        if length <= 0 or length > 90:
            raise ToolFailure(INVALID_ARGUMENT, "current window must be 1..90 days")
        prev_end = args.current_start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=length - 1)
        stores = []
        for store_id in args.store_ids:
            self._require_store_in_scope(store_id, context)
            current = self._store_metrics(
                store_id, args.sku, args.current_start, args.current_end
            )
            previous = self._store_metrics(store_id, args.sku, prev_start, prev_end)
            comparison = compare_sales(previous.total_units, current.total_units)
            stores.append(
                c.StoreComparison(
                    store_id=store_id,
                    sku=args.sku,
                    current_units=current.total_units,
                    previous_units=previous.total_units,
                    relative_change=(
                        str(comparison.relative_change)
                        if comparison.relative_change is not None
                        else None
                    ),
                    declined=comparison.declined,
                    complete=current.complete and previous.complete,
                )
            )
        return c.ComparisonResult(stores=stores)

    def _get_order(
        self, args: c.GetOrderStatusArgs, context: ExecutionContext
    ) -> c.OrderResult:
        order = self._erp.get_order(args.order_id)
        if not context.allows_region(
            str(self._erp.get_store(str(order["store_id"]))["region"])
        ):
            raise ToolFailure(
                UNAUTHORIZED, "order store is outside the actor's regions"
            )
        return c.OrderResult(**order)

    def _search_policies(
        self, args: c.SearchCompanyPoliciesArgs, context: ExecutionContext
    ) -> c.SearchPoliciesResult:
        if self._policy_retriever is None:
            raise ToolFailure(
                UPSTREAM_UNAVAILABLE,
                "policy retrieval is not configured",
                retryable=False,
            )
        from retailops.application.principal import Principal

        principal = Principal(
            user_id=context.actor_id,
            role=context.role,  # type: ignore[arg-type]
            regions=context.regions,
        )
        result = self._policy_retriever(principal, args.query, args.top_k)
        return c.SearchPoliciesResult(
            citations=[
                c.CitationOut(
                    **(
                        asdict(cast(Any, citation))
                        if is_dataclass(citation)
                        else vars(citation)
                    )
                )
                for citation in result.citations
            ],
            abstained=bool(result.abstained),
            abstain_reason=result.abstain_reason,
        )

    def _calculate_transfer(
        self, args: c.CalculateStockTransferArgs, context: ExecutionContext
    ) -> c.TransferCalculationResult:
        source_store = self._require_store_in_scope(args.source_store_id, context)
        target_store = self._require_store_in_scope(args.target_store_id, context)
        inventory = {
            r["store_id"]: r
            for r in self._erp.list_inventory(
                args.sku, [args.source_store_id, args.target_store_id]
            )
        }
        source_inv = inventory.get(args.source_store_id)
        target_inv = inventory.get(args.target_store_id)
        if source_inv is None or target_inv is None:
            raise ToolFailure(NOT_FOUND, "inventory row not found for sku/store")

        def snapshot(row: dict[str, Any]) -> InventorySnapshot:
            return InventorySnapshot(
                store_id=str(row["store_id"]),
                sku=str(row["sku"]),
                available_units=int(row["available_units"]),
                inventory_version=int(row["inventory_version"]),
                as_of=datetime.fromisoformat(str(row["as_of"]).replace("Z", "+00:00")),
            )

        # Latest complete business day in store-local time, then a 7-day window.
        as_of_local = snapshot(source_inv).as_of.astimezone(STORE_TIMEZONE)
        window_end = as_of_local.date() - timedelta(days=1)
        window_start = window_end - timedelta(days=6)

        def daily_units(store_id: str) -> list[int]:
            rows = self._sales_for(store_id, args.sku, window_start, window_end)
            by_date = {
                date.fromisoformat(str(r["business_date"])): int(r["units"])
                for r in rows
            }
            units: list[int] = []
            for offset in range(7):
                day = window_start + timedelta(days=offset)
                if day not in by_date:
                    return units  # incomplete evidence: short list signals missing days
                units.append(by_date[day])
            return units

        def stock(value: StoreStock | None) -> c.StoreStockResult | None:
            if value is None:
                return None
            return c.StoreStockResult(
                units_now=value.units_now,
                sold_in_window=value.sold_in_window,
                units_after=value.units_after,
                days_now=None if value.days_now is None else str(value.days_now),
                days_after=None if value.days_after is None else str(value.days_after),
            )

        recommendation = calculate_transfer(
            source_store=Store(
                store_id=args.source_store_id,
                region=str(source_store["region"]),
                name=str(source_store["name"]),
            ),
            target_store=Store(
                store_id=args.target_store_id,
                region=str(target_store["region"]),
                name=str(target_store["name"]),
            ),
            source_inventory=snapshot(source_inv),
            target_inventory=snapshot(target_inv),
            source_daily_units=daily_units(args.source_store_id),
            target_daily_units=daily_units(args.target_store_id),
        )
        return c.TransferCalculationResult(
            sku=args.sku,
            source_store_id=args.source_store_id,
            target_store_id=args.target_store_id,
            outcome=recommendation.outcome,
            suggested_quantity=recommendation.suggested_quantity,
            source_excess=recommendation.source_excess,
            target_shortage=recommendation.target_shortage,
            reason_codes=list(recommendation.reason_codes),
            source_inventory_version=int(source_inv["inventory_version"]),
            target_inventory_version=int(target_inv["inventory_version"]),
            source_stock=stock(recommendation.source_stock),
            target_stock=stock(recommendation.target_stock),
            window_end=window_end,
            window_start=window_start,
        )

    def _create_transfer(
        self, args: c.CreateTransferRequestArgs, context: ExecutionContext
    ) -> c.TransferStatusResult:
        # Only reachable when allow_write_tools is enabled by server composition (M4).
        created = self._erp.create_transfer_request(args.model_dump(mode="json"))
        return c.TransferStatusResult(
            found=True,
            operation_key=args.operation_key,
            status=str(created.get("status")),
            request_id=str(created.get("request_id")),
            payload_hash=str(created.get("payload_hash")),
        )

    def _transfer_status(
        self, args: c.GetTransferStatusArgs, context: ExecutionContext
    ) -> c.TransferStatusResult:
        row = self._erp.get_transfer_by_key(args.operation_key)
        if row is None:
            return c.TransferStatusResult(found=False, operation_key=args.operation_key)
        return c.TransferStatusResult(
            found=True,
            operation_key=args.operation_key,
            status=str(row.get("status")),
            request_id=str(row.get("request_id")),
            payload_hash=str(row.get("payload_hash")),
        )
