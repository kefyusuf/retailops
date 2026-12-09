"""ERP model schema smoke on real PostgreSQL (M1.1): fixture insert + constraints.

Uses a disposable schema in the configured test database (via the connection's
``search_path`` server setting) and drops it afterwards. Skipped without a
database URL; fails without one under CI (never a silent pass).
"""

import os
from pathlib import Path

import pytest
from retailops.domain.fixtures import load_fixtures
from retailops.infrastructure.erp_models import (
    DailySalesRow,
    ErpBase,
    InventoryRow,
    OrderRow,
    ProductRow,
    StoreRow,
    TransferRequestRow,
)
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

pytestmark = pytest.mark.integration

SCHEMA = "m11_test_schema"
ROOT = Path(__file__).resolve().parents[2]


def _url() -> str:
    return os.getenv("TEST_DATABASE_URL") or os.getenv("RETAILOPS_DATABASE_URL") or ""


def test_erp_schema_fixture_insert_and_constraints() -> None:
    url = _url()
    if not url:
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL/RETAILOPS_DATABASE_URL not set in CI")
        pytest.skip("TEST_DATABASE_URL not set")

    data = load_fixtures(ROOT / "fixtures" / "retail")
    admin = create_engine(url)
    scoped = create_engine(url, connect_args={"options": f"-csearch_path={SCHEMA}"})
    try:
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
            conn.execute(text(f"CREATE SCHEMA {SCHEMA}"))
        ErpBase.metadata.create_all(scoped, checkfirst=False)

        with Session(scoped) as session:
            session.add_all(
                [
                    StoreRow(
                        store_id=s.store_id,
                        region=s.region,
                        name=s.name,
                        timezone=s.timezone,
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
            session.flush()
            assert (
                session.execute(text("SELECT count(*) FROM daily_sales")).scalar_one()
                == 112
            )

            # Duplicate sales PK rejected by the database (savepoint isolates failure).
            with pytest.raises(IntegrityError), session.begin_nested():
                session.execute(
                    text(
                        "INSERT INTO daily_sales VALUES "
                        "('IST-001','SKU-1042','2026-12-06',1,1)"
                    )
                )

            # Negative units rejected by CHECK constraint.
            with pytest.raises(IntegrityError), session.begin_nested():
                session.execute(
                    text(
                        "INSERT INTO inventory VALUES ('IST-001','SKU-1042',-1,1,now())"
                    )
                )

            # At most one OPEN transfer request per SKU/source/target.
            session.add(
                TransferRequestRow(
                    request_id="req-1",
                    operation_key="op-1",
                    payload_hash="a" * 64,
                    sku="SKU-1042",
                    source_store_id="IST-002",
                    target_store_id="IST-001",
                    quantity=26,
                    source_inventory_version=1,
                    target_inventory_version=1,
                    status="OPEN",
                )
            )
            session.flush()
            with pytest.raises(IntegrityError), session.begin_nested():
                session.add(
                    TransferRequestRow(
                        request_id="req-2",
                        operation_key="op-2",
                        payload_hash="b" * 64,
                        sku="SKU-1042",
                        source_store_id="IST-002",
                        target_store_id="IST-001",
                        quantity=10,
                        source_inventory_version=1,
                        target_inventory_version=1,
                        status="OPEN",
                    )
                )
                session.flush()
            session.rollback()
    finally:
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        scoped.dispose()
        admin.dispose()
