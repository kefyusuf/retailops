"""Mock ERP contract tests on real PostgreSQL (M1.2 RED).

Disposable schemas: ERP tables in ``erp_test_schema``; the mock app is wired to a
Session factory bound to that schema. Seeded from the deterministic fixtures.
"""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mock_erp.app import create_app
from retailops.domain.fixtures import load_fixtures
from retailops.infrastructure.erp_models import (
    DailySalesRow,
    ErpBase,
    InventoryRow,
    OrderRow,
    ProductRow,
    StoreRow,
)
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

SCHEMA = "erp_test_schema"
ROOT = Path(__file__).resolve().parents[2]
PAYLOAD = {
    "operation_key": "op-m12-1",
    "payload_hash": "a" * 64,
    "sku": "SKU-1042",
    "source_store_id": "IST-002",
    "target_store_id": "IST-001",
    "quantity": 26,
    "source_inventory_version": 1,
    "target_inventory_version": 1,
}


def _seed(session: Session) -> None:
    data = load_fixtures(ROOT / "fixtures" / "retail")
    session.add_all(
        [
            StoreRow(
                store_id=s.store_id, region=s.region, name=s.name, timezone=s.timezone
            )
            for s in data.stores
        ]
    )
    session.add_all(
        [
            ProductRow(
                sku=p.sku,
                name=p.name,
                category=p.category,
                unit_price_minor=p.unit_price_minor,
            )
            for p in data.products
        ]
    )
    session.flush()
    session.add_all(
        [
            InventoryRow(
                store_id=i.store_id,
                sku=i.sku,
                available_units=i.available_units,
                inventory_version=i.inventory_version,
                as_of=i.as_of,
            )
            for i in data.inventory
        ]
    )
    session.add_all(
        [
            DailySalesRow(
                store_id=s.store_id,
                sku=s.sku,
                business_date=s.business_date,
                units=s.units,
                net_sales_minor=s.net_sales_minor,
            )
            for s in data.sales
        ]
    )
    session.add_all(
        [
            OrderRow(
                order_id=o.order_id,
                store_id=o.store_id,
                status=o.status,
                updated_at=o.updated_at,
            )
            for o in data.orders
        ]
    )
    session.commit()


@pytest.fixture()
def erp_client():
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("RETAILOPS_DATABASE_URL") or ""
    if not url:
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL/RETAILOPS_DATABASE_URL not set in CI")
        pytest.skip("TEST_DATABASE_URL not set")
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    admin = create_engine(url)
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        conn.execute(text(f"CREATE SCHEMA {SCHEMA}"))
    scoped = create_engine(url, connect_args={"options": f"-csearch_path={SCHEMA}"})
    ErpBase.metadata.create_all(scoped, checkfirst=False)
    factory = sessionmaker(bind=scoped, expire_on_commit=False)
    with Session(scoped) as session:
        _seed(session)
    app = create_app(session_factory=factory)
    yield TestClient(app)
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    scoped.dispose()
    admin.dispose()


def test_lifespan_starts_with_injected_factory(erp_client: TestClient) -> None:
    # Entering the context runs lifespan (create_all + seed-if-empty); this
    # guards the production startup path that plain TestClient(client) skips.
    with erp_client as client:
        assert client.get("/erp/stores/IST-001").status_code == 200


def test_read_endpoints_return_fixture_data(erp_client: TestClient) -> None:
    product = erp_client.get("/erp/products/SKU-1042")
    assert product.status_code == 200
    assert product.json()["unit_price_minor"] == 10000

    inventory = erp_client.get(
        "/erp/inventory", params={"sku": "SKU-1042", "store_ids": "IST-001,IST-002"}
    )
    assert inventory.status_code == 200
    rows = {r["store_id"]: r for r in inventory.json()}
    assert rows["IST-001"]["available_units"] == 2
    assert rows["IST-001"]["region"] == "IST"

    sales = erp_client.get(
        "/erp/sales",
        params={
            "store_id": "IST-001",
            "sku": "SKU-1042",
            "start": "2026-11-30",
            "end": "2026-12-06",
        },
    )
    assert sales.status_code == 200
    assert len(sales.json()) == 7
    assert sum(r["units"] for r in sales.json()) == 28

    order = erp_client.get("/erp/orders/ORD-001")
    assert order.status_code == 200
    assert order.json()["status"] == "SHIPPED"


def test_create_transfer_request_idempotent_same_key_same_payload(
    erp_client: TestClient,
) -> None:
    first = erp_client.post("/erp/transfer-requests", json=PAYLOAD)
    assert first.status_code == 201
    body = first.json()
    assert body["status"] == "OPEN"
    assert body["quantity"] == 26

    again = erp_client.post("/erp/transfer-requests", json=PAYLOAD)
    assert again.status_code == 200
    assert again.json()["request_id"] == body["request_id"]

    by_key = erp_client.get("/erp/transfer-requests/by-key/op-m12-1")
    assert by_key.status_code == 200
    assert by_key.json()["request_id"] == body["request_id"]


def test_same_key_different_payload_conflicts(erp_client: TestClient) -> None:
    assert erp_client.post("/erp/transfer-requests", json=PAYLOAD).status_code == 201
    changed = {**PAYLOAD, "quantity": 10, "payload_hash": "b" * 64}
    response = erp_client.post("/erp/transfer-requests", json=changed)
    assert response.status_code == 409
    assert response.json()["code"] == "OPERATION_KEY_CONFLICT"


def test_stale_inventory_version_rejected(erp_client: TestClient) -> None:
    stale = {**PAYLOAD, "operation_key": "op-m12-stale", "source_inventory_version": 99}
    response = erp_client.post("/erp/transfer-requests", json=stale)
    assert response.status_code == 409
    assert response.json()["code"] == "STALE_INVENTORY_VERSION"


def test_second_open_request_same_route_rejected_and_stock_unchanged(
    erp_client: TestClient,
) -> None:
    assert erp_client.post("/erp/transfer-requests", json=PAYLOAD).status_code == 201
    second = {**PAYLOAD, "operation_key": "op-m12-2", "payload_hash": "c" * 64}
    response = erp_client.post("/erp/transfer-requests", json=second)
    assert response.status_code == 409
    assert response.json()["code"] == "OPEN_REQUEST_EXISTS"

    inventory = erp_client.get(
        "/erp/inventory", params={"sku": "SKU-1042", "store_ids": "IST-002"}
    )
    assert inventory.json()[0]["available_units"] == 100  # request never moves stock


def test_by_key_not_found_is_explicit(erp_client: TestClient) -> None:
    response = erp_client.get("/erp/transfer-requests/by-key/nope")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"
