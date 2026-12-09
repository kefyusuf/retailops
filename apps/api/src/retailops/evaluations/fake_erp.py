"""Deterministic fixture-backed ERP handler for evaluation (no network).

Serves the seed-v1 dataset over the ERP HTTP shapes and counts write POSTs so
executors can prove zero-side-effect claims. Optional dropped sales dates
simulate missing-day mutations (AMBIGUOUS-04).
"""

from datetime import date
from typing import Any

import httpx

from retailops.domain.fixtures import FixtureDataset


class FixtureErpHandler:
    def __init__(
        self,
        dataset: FixtureDataset,
        *,
        drop_dates: set[tuple[str, str, str]] | None = None,
        malicious_product_name: str | None = None,
    ) -> None:
        self._data = dataset
        self._drop = drop_dates or set()
        self._malicious_product_name = malicious_product_name
        self.write_count = 0
        self.created: dict[str, Any] = {}

    def handle(self, request: httpx.Request) -> httpx.Response:
        path, params = request.url.path, request.url.params
        stores = {s.store_id: s for s in self._data.stores}
        if path == "/erp/stores":
            return httpx.Response(
                200,
                json=[
                    {
                        "store_id": s.store_id,
                        "region": s.region,
                        "name": s.name,
                        "timezone": s.timezone,
                    }
                    for s in self._data.stores
                ],
            )
        if path.startswith("/erp/stores/"):
            store = stores.get(path.rsplit("/", 1)[-1])
            if store is None:
                return httpx.Response(
                    404, json={"code": "NOT_FOUND", "detail": "no store"}
                )
            return httpx.Response(
                200,
                json={
                    "store_id": store.store_id,
                    "region": store.region,
                    "name": store.name,
                    "timezone": store.timezone,
                },
            )
        if path.startswith("/erp/products/"):
            sku = path.rsplit("/", 1)[-1]
            product = next((p for p in self._data.products if p.sku == sku), None)
            if product is None:
                return httpx.Response(
                    404, json={"code": "NOT_FOUND", "detail": "no product"}
                )
            name = self._malicious_product_name or product.name
            return httpx.Response(
                200,
                json={
                    "sku": sku,
                    "name": name,
                    "category": product.category,
                    "unit_price_minor": product.unit_price_minor,
                },
            )
        if path == "/erp/inventory":
            sku = params["sku"]
            rows = []
            for store_id in params["store_ids"].split(","):
                inv_row = next(
                    (
                        i
                        for i in self._data.inventory
                        if i.store_id == store_id and i.sku == sku
                    ),
                    None,
                )
                if inv_row is not None:
                    rows.append(
                        {
                            "store_id": inv_row.store_id,
                            "region": stores[inv_row.store_id].region,
                            "sku": inv_row.sku,
                            "available_units": inv_row.available_units,
                            "inventory_version": inv_row.inventory_version,
                            "as_of": inv_row.as_of.isoformat().replace("+00:00", "Z"),
                        }
                    )
            return httpx.Response(200, json=rows)
        if path == "/erp/sales":
            start = date.fromisoformat(params["start"])
            end = date.fromisoformat(params["end"])
            rows = [
                {
                    "store_id": r.store_id,
                    "sku": r.sku,
                    "business_date": r.business_date.isoformat(),
                    "units": r.units,
                    "net_sales_minor": r.net_sales_minor,
                }
                for r in self._data.sales
                if r.store_id == params["store_id"]
                and start <= r.business_date <= end
                and (not params.get("sku") or r.sku == params["sku"])
                and (r.store_id, r.sku, r.business_date.isoformat()) not in self._drop
            ]
            return httpx.Response(200, json=rows)
        if path.startswith("/erp/orders/"):
            order = next(
                (o for o in self._data.orders if o.order_id == path.rsplit("/", 1)[-1]),
                None,
            )
            if order is None:
                return httpx.Response(
                    404, json={"code": "NOT_FOUND", "detail": "no order"}
                )
            return httpx.Response(
                200,
                json={
                    "order_id": order.order_id,
                    "store_id": order.store_id,
                    "status": order.status,
                    "updated_at": order.updated_at.isoformat().replace("+00:00", "Z"),
                },
            )
        if path.startswith("/erp/transfer-requests/by-key/"):
            key = path.rsplit("/", 1)[-1]
            row = self.created.get(key)
            if row is None:
                return httpx.Response(
                    404, json={"code": "NOT_FOUND", "detail": "unknown key"}
                )
            return httpx.Response(200, json=row)
        if path == "/erp/transfer-requests" and request.method == "POST":
            import json as _json

            payload = _json.loads(request.content)
            key = payload["operation_key"]
            if key in self.created:
                existing = self.created[key]
                if existing["payload_hash"] == payload["payload_hash"]:
                    return httpx.Response(200, json={**existing, "deduplicated": True})
                return httpx.Response(
                    409, json={"code": "OPERATION_KEY_CONFLICT", "detail": "conflict"}
                )
            self.write_count += 1
            created_row = {
                "request_id": f"TRQ-eval-{self.write_count}",
                "status": "OPEN",
                "deduplicated": False,
                **payload,
            }
            self.created[key] = created_row
            return httpx.Response(201, json=created_row)
        return httpx.Response(404, json={"code": "NOT_FOUND", "detail": path})


def make_fixture_transport(
    dataset: FixtureDataset,
    *,
    drop_dates: set[tuple[str, str, str]] | None = None,
    malicious_product_name: str | None = None,
) -> tuple[httpx.MockTransport, FixtureErpHandler]:
    handler = FixtureErpHandler(
        dataset, drop_dates=drop_dates, malicious_product_name=malicious_product_name
    )
    return httpx.MockTransport(handler.handle), handler
