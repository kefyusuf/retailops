"""Typed tool gateway contract tests (M1.3 RED) with a deterministic fake ERP transport."""

import json
from datetime import date, timedelta

import httpx
import pytest
from retailops.infrastructure.erp_client import HttpErpClient
from retailops.tools.gateway import ExecutionContext, ToolGateway

REGIONS = {"IST-001": "IST", "IST-002": "IST", "IST-003": "IST", "ANK-001": "ANK"}
CTX = ExecutionContext(
    actor_id="analyst-ist",
    role="analyst",
    regions=frozenset({"IST"}),
    run_id="run_test",
    trace_id="trace_test",
)


def fake_erp_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    params = request.url.params
    if path.startswith("/erp/products/"):
        sku = path.rsplit("/", 1)[-1]
        if sku == "SKU-HUGE":
            return httpx.Response(
                200,
                json={
                    "sku": sku,
                    "name": "x" * 40000,
                    "category": "apparel",
                    "unit_price_minor": 10000,
                },
            )
        if sku == "SKU-TIMEOUT":
            raise httpx.ConnectTimeout("timed out", request=request)
        return httpx.Response(
            200,
            json={
                "sku": sku,
                "name": "Basic Shirt",
                "category": "apparel",
                "unit_price_minor": 10000,
            },
        )
    if path.startswith("/erp/stores/"):
        store_id = path.rsplit("/", 1)[-1]
        if store_id not in REGIONS:
            return httpx.Response(404, json={"code": "NOT_FOUND", "detail": "no store"})
        return httpx.Response(
            200,
            json={
                "store_id": store_id,
                "region": REGIONS[store_id],
                "name": store_id,
                "timezone": "Europe/Istanbul",
            },
        )
    if path == "/erp/inventory":
        sku = params["sku"]
        rows = []
        for store_id in params["store_ids"].split(","):
            units = {"IST-001": 2, "IST-002": 100, "ANK-001": 80}.get(store_id, 5)
            if sku == "SKU-HUGE":
                rows = [
                    {
                        "store_id": store_id,
                        "region": REGIONS[store_id],
                        "sku": sku,
                        "available_units": 1,
                        "inventory_version": 1,
                        "as_of": "2026-12-07T09:00:00Z",
                    }
                    for _ in range(101)
                ]
                return httpx.Response(200, json=rows)
            rows.append(
                {
                    "store_id": store_id,
                    "region": REGIONS[store_id],
                    "sku": sku,
                    "available_units": units,
                    "inventory_version": 1,
                    "as_of": "2026-12-07T09:00:00Z",
                }
            )
        return httpx.Response(200, json=rows)
    if path == "/erp/sales":
        store_id = params["store_id"]
        start = date.fromisoformat(params["start"])
        end = date.fromisoformat(params["end"])
        rows = []
        day = start
        while day <= end:
            units = 8 if day < date(2026, 11, 30) else 4
            rows.append(
                {
                    "store_id": store_id,
                    "sku": params.get("sku", "SKU-1042"),
                    "business_date": day.isoformat(),
                    "units": units,
                    "net_sales_minor": units * 10000,
                }
            )
            day += timedelta(days=1)
        return httpx.Response(200, json=rows)
    if path.startswith("/erp/orders/"):
        return httpx.Response(
            200,
            json={
                "order_id": "ORD-001",
                "store_id": "IST-001",
                "status": "SHIPPED",
                "updated_at": "2026-12-06T12:00:00Z",
            },
        )
    if path.startswith("/erp/transfer-requests/by-key/"):
        return httpx.Response(404, json={"code": "NOT_FOUND", "detail": "unknown key"})
    if path == "/erp/transfer-requests" and request.method == "POST":
        received = json.loads(request.content)
        return httpx.Response(
            201, json={"request_id": "TRQ-test", "status": "OPEN", **received}
        )
    return httpx.Response(404, json={"code": "NOT_FOUND", "detail": path})


@pytest.fixture()
def gateway() -> ToolGateway:
    client = HttpErpClient(
        "http://erp.test", transport=httpx.MockTransport(fake_erp_handler)
    )
    return ToolGateway(erp_client=client)


def test_unknown_tool_rejected(gateway: ToolGateway) -> None:
    result = gateway.call("drop_table", {}, context=CTX, agent="inventory")
    assert not result.ok
    assert result.error_code == "UNKNOWN_TOOL"


def test_invalid_arguments_rejected(gateway: ToolGateway) -> None:
    result = gateway.call(
        "get_product", {"sku": 123, "extra": True}, context=CTX, agent="inventory"
    )
    assert not result.ok
    assert result.error_code == "INVALID_ARGUMENT"


def test_agent_allowlist_enforced(gateway: ToolGateway) -> None:
    result = gateway.call(
        "get_product", {"sku": "SKU-1042"}, context=CTX, agent="policy"
    )
    assert not result.ok
    assert result.error_code == "UNAUTHORIZED"


def test_get_product_success_evidence_ready(gateway: ToolGateway) -> None:
    result = gateway.call(
        "get_product", {"sku": "SKU-1042"}, context=CTX, agent="inventory"
    )
    assert result.ok, result.error_detail
    assert result.data["unit_price_minor"] == 10000
    assert result.evidence_id
    assert len(result.argument_digest) == 64
    assert result.tool == "get_product"


def test_cross_scope_inventory_denied(gateway: ToolGateway) -> None:
    result = gateway.call(
        "get_store_inventory",
        {"store_ids": ["ANK-001"], "sku": "SKU-1042"},
        context=CTX,
        agent="inventory",
    )
    assert not result.ok
    assert result.error_code == "UNAUTHORIZED"


def test_inventory_and_sales_success(gateway: ToolGateway) -> None:
    inv = gateway.call(
        "get_store_inventory",
        {"store_ids": ["IST-001", "IST-002"], "sku": "SKU-1042"},
        context=CTX,
        agent="sales",
    )
    assert inv.ok, inv.error_detail
    assert inv.data["rows"][0]["available_units"] == 2

    sales = gateway.call(
        "get_sales_metrics",
        {
            "store_ids": ["IST-001"],
            "sku": "SKU-1042",
            "start_date": "2026-11-30",
            "end_date": "2026-12-06",
        },
        context=CTX,
        agent="sales",
    )
    assert sales.ok, sales.error_detail
    assert sales.data["stores"][0]["total_units"] == 28
    assert sales.data["stores"][0]["complete"] is True


def test_compare_store_sales_decline(gateway: ToolGateway) -> None:
    result = gateway.call(
        "compare_store_sales",
        {
            "store_ids": ["IST-001"],
            "sku": "SKU-1042",
            "current_start": "2026-11-30",
            "current_end": "2026-12-06",
        },
        context=CTX,
        agent="sales",
    )
    assert result.ok, result.error_detail
    assert result.data["stores"][0]["declined"] is True


def test_calculate_stock_transfer_golden(gateway: ToolGateway) -> None:
    result = gateway.call(
        "calculate_stock_transfer",
        {"sku": "SKU-1042", "source_store_id": "IST-002", "target_store_id": "IST-001"},
        context=CTX,
        agent="inventory",
    )
    assert result.ok, result.error_detail
    assert result.data["suggested_quantity"] == 26
    assert result.data["outcome"] == "recommend_transfer"
    assert result.data["target_stock"] == {
        "units_now": 2,
        "sold_in_window": 28,
        "units_after": 28,
        "days_now": "1/2",
        "days_after": "7",
    }
    assert result.data["source_stock"]["days_after"] == "37/2"
    assert "name" not in str(result.data)


def test_order_status_success(gateway: ToolGateway) -> None:
    result = gateway.call(
        "get_order_status", {"order_id": "ORD-001"}, context=CTX, agent="sales"
    )
    assert result.ok, result.error_detail
    assert result.data["status"] == "SHIPPED"


def test_oversized_result_capped(gateway: ToolGateway) -> None:
    result = gateway.call(
        "get_product",
        {"sku": "SKU-HUGE"},
        context=CTX,
        agent="inventory",
    )
    assert not result.ok
    assert result.error_code == "RESULT_TOO_LARGE"


def test_erp_timeout_mapped(gateway: ToolGateway) -> None:
    result = gateway.call(
        "get_product", {"sku": "SKU-TIMEOUT"}, context=CTX, agent="inventory"
    )
    assert not result.ok
    assert result.error_code == "TIMEOUT"


def test_policy_search_unavailable_until_m3(gateway: ToolGateway) -> None:
    result = gateway.call(
        "search_company_policies",
        {"query": "transfer policy", "top_k": 3},
        context=CTX,
        agent="policy",
    )
    assert not result.ok
    assert result.error_code == "UPSTREAM_UNAVAILABLE"


def test_write_tool_disabled_for_runtime(gateway: ToolGateway) -> None:
    result = gateway.call(
        "create_transfer_request",
        {
            "operation_key": "op-1",
            "payload_hash": "a" * 64,
            "sku": "SKU-1042",
            "source_store_id": "IST-002",
            "target_store_id": "IST-001",
            "quantity": 26,
            "source_inventory_version": 1,
            "target_inventory_version": 1,
        },
        context=CTX,
        agent="executor",
    )
    assert not result.ok
    assert result.error_code == "TOOL_DISABLED"


def test_transfer_status_not_found_is_explicit_data(gateway: ToolGateway) -> None:
    result = gateway.call(
        "get_transfer_status",
        {"operation_key": "missing"},
        context=CTX,
        agent="executor",
    )
    assert result.ok, result.error_detail
    assert result.data["found"] is False
