"""Mock ERP HTTP client (typed adapter over the ERP REST surface).

Timeouts: 5s default per TOOL-CONTRACT read budget. Errors surface as
``ErpError`` carrying the ERP problem code/status; transport failures raise
``httpx`` exceptions for the gateway to map (TIMEOUT / UPSTREAM_UNAVAILABLE).
"""

from collections.abc import Callable
from typing import Any

import httpx


class ErpError(Exception):
    def __init__(self, status_code: int, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.status_code = status_code
        self.code = code
        self.detail = detail


class HttpErpClient:
    def __init__(
        self,
        base_url: str,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 5.0,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"), timeout=timeout, transport=transport
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> httpx.Response:
        return self._client.request(method, path, params=params, json=json_body)

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.status_code < 400:
            return
        code = "UPSTREAM_UNAVAILABLE"
        detail = ""
        try:
            body = response.json()
            code = str(body.get("code", code))
            detail = str(body.get("detail", ""))
        except ValueError:
            pass
        raise ErpError(response.status_code, code, detail)

    def get_product(self, sku: str) -> dict[str, Any]:
        response = self._request("GET", f"/erp/products/{sku}")
        self._raise_for_status(response)
        return dict(response.json())

    def list_stores(self) -> list[dict[str, Any]]:
        response = self._request("GET", "/erp/stores")
        self._raise_for_status(response)
        return list(response.json())

    def get_store(self, store_id: str) -> dict[str, Any]:
        response = self._request("GET", f"/erp/stores/{store_id}")
        self._raise_for_status(response)
        return dict(response.json())

    def list_inventory(self, sku: str, store_ids: list[str]) -> list[dict[str, Any]]:
        response = self._request(
            "GET",
            "/erp/inventory",
            params={"sku": sku, "store_ids": ",".join(store_ids)},
        )
        self._raise_for_status(response)
        return list(response.json())

    def list_sales(
        self,
        store_id: str,
        start: str,
        end: str,
        sku: str | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"store_id": store_id, "start": start, "end": end}
        if sku is not None:
            params["sku"] = sku
        response = self._request("GET", "/erp/sales", params=params)
        self._raise_for_status(response)
        return list(response.json())

    def get_order(self, order_id: str) -> dict[str, Any]:
        response = self._request("GET", f"/erp/orders/{order_id}")
        self._raise_for_status(response)
        return dict(response.json())

    def create_transfer_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Server-only write adapter. 201 (created) and 200 (deduplicated replay)
        are both success; conflicts raise ErpError with the ERP problem code."""
        response = self._request("POST", "/erp/transfer-requests", json_body=payload)
        self._raise_for_status(response)
        return dict(response.json())

    def get_transfer_by_key(self, operation_key: str) -> dict[str, Any] | None:
        response = self._request(
            "GET", f"/erp/transfer-requests/by-key/{operation_key}"
        )
        if response.status_code == 404:
            return None
        self._raise_for_status(response)
        return dict(response.json())


def make_store_directory(base_url: str) -> Callable[[], list[dict[str, Any]]]:
    """List all ERP stores; callers must limit them to the actor's regions."""
    client = HttpErpClient(base_url)

    def load() -> list[dict[str, Any]]:
        try:
            return client.list_stores()
        except (ErpError, httpx.HTTPError) as exc:
            raise RuntimeError("mock ERP unavailable") from exc

    return load


def make_store_region_resolver(base_url: str) -> Callable[[str], str | None]:
    """Resolve store_id → region via the mock ERP; None means unknown store.

    Transport/upstream failures raise RuntimeError so callers can surface 503
    rather than guessing scope.
    """
    client = HttpErpClient(base_url)

    def resolve(store_id: str) -> str | None:
        try:
            store = client.get_store(store_id)
        except ErpError as exc:
            if exc.status_code == 404:
                return None
            raise RuntimeError(f"mock ERP returned {exc.status_code}") from exc
        except httpx.HTTPError as exc:
            raise RuntimeError("mock ERP unreachable") from exc
        region = store.get("region")
        return str(region) if isinstance(region, str) else None

    return resolve
