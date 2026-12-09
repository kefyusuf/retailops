"""ERP HTTP adapter isolated tests (M1.3 RED): dedupe/conflict mapping."""

import json

import httpx
import pytest
from retailops.infrastructure.erp_client import ErpError, HttpErpClient

PAYLOAD = {
    "operation_key": "op-1",
    "payload_hash": "a" * 64,
    "sku": "SKU-1042",
    "source_store_id": "IST-002",
    "target_store_id": "IST-001",
    "quantity": 26,
    "source_inventory_version": 1,
    "target_inventory_version": 1,
}
CREATED = {"request_id": "TRQ-1", "status": "OPEN", "deduplicated": False, **PAYLOAD}


def handler(request: httpx.Request) -> httpx.Response:
    if request.url.path != "/erp/transfer-requests":
        return httpx.Response(404, json={"code": "NOT_FOUND"})
    received = json.loads(request.content)
    if received["quantity"] == 99:
        return httpx.Response(
            409, json={"code": "OPERATION_KEY_CONFLICT", "detail": "conflict"}
        )
    if received["operation_key"] == "op-dup":
        return httpx.Response(200, json={**CREATED, "deduplicated": True})
    return httpx.Response(201, json=CREATED)


@pytest.fixture()
def client() -> HttpErpClient:
    return HttpErpClient("http://erp.test", transport=httpx.MockTransport(handler))


def test_create_transfer_returns_typed_record(client: HttpErpClient) -> None:
    created = client.create_transfer_request(PAYLOAD)
    assert created["request_id"] == "TRQ-1"
    assert created["deduplicated"] is False


def test_create_transfer_deduplicated_replay(client: HttpErpClient) -> None:
    replayed = client.create_transfer_request({**PAYLOAD, "operation_key": "op-dup"})
    assert replayed["request_id"] == "TRQ-1"
    assert replayed["deduplicated"] is True


def test_create_transfer_conflict_raises_typed_error(client: HttpErpClient) -> None:
    with pytest.raises(ErpError) as excinfo:
        client.create_transfer_request({**PAYLOAD, "quantity": 99})
    assert excinfo.value.code == "OPERATION_KEY_CONFLICT"
    assert excinfo.value.status_code == 409
