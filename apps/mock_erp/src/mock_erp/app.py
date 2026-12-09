"""Mock ERP REST service.

Read endpoints serve the deterministic fixture dataset from PostgreSQL.
``POST /erp/transfer-requests`` creates a transfer *request* record only —
stock is never moved. Creation is transactional: operation-key dedupe
(same key + same payload returns the existing request; same key + different
payload conflicts), expected-inventory-version compare under row locks taken
in deterministic order, and at most one OPEN request per SKU/source/target
(partial unique index in the schema).
"""

import os
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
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
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

OPEN_STATUS = "OPEN"


class Problem(Exception):
    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


def _seed_if_empty(factory: sessionmaker[Session]) -> None:
    fixture_dir = Path(os.getenv("MOCK_ERP_FIXTURE_DIR", "fixtures/retail"))
    if not fixture_dir.is_dir():
        return
    data = load_fixtures(fixture_dir)
    with factory() as session:
        if session.scalar(select(func.count()).select_from(StoreRow)):
            return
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
        session.commit()


class ProductResponse(BaseModel):
    sku: str
    name: str
    category: str
    unit_price_minor: int


class StoreResponse(BaseModel):
    store_id: str
    region: str
    name: str
    timezone: str


class InventoryResponse(BaseModel):
    store_id: str
    region: str
    sku: str
    available_units: int
    inventory_version: int
    as_of: datetime


class SalesResponse(BaseModel):
    store_id: str
    sku: str
    business_date: date
    units: int
    net_sales_minor: int


class OrderResponse(BaseModel):
    order_id: str
    store_id: str
    status: str
    updated_at: datetime


class TransferCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    operation_key: str = Field(min_length=1, max_length=128)
    payload_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    sku: str = Field(min_length=1, max_length=64)
    source_store_id: str = Field(min_length=1, max_length=32)
    target_store_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(ge=1, le=50)
    source_inventory_version: int = Field(ge=1)
    target_inventory_version: int = Field(ge=1)


class TransferResponse(BaseModel):
    request_id: str
    operation_key: str
    payload_hash: str
    sku: str
    source_store_id: str
    target_store_id: str
    quantity: int
    source_inventory_version: int
    target_inventory_version: int
    status: str
    deduplicated: bool = False


def _to_response(
    row: TransferRequestRow, *, deduplicated: bool = False
) -> TransferResponse:
    return TransferResponse(
        request_id=row.request_id,
        operation_key=row.operation_key,
        payload_hash=row.payload_hash,
        sku=row.sku,
        source_store_id=row.source_store_id,
        target_store_id=row.target_store_id,
        quantity=row.quantity,
        source_inventory_version=row.source_inventory_version,
        target_inventory_version=row.target_inventory_version,
        status=row.status,
        deduplicated=deduplicated,
    )


def _same_payload(row: TransferRequestRow, payload: TransferCreateRequest) -> bool:
    return (
        row.payload_hash == payload.payload_hash
        and row.sku == payload.sku
        and row.source_store_id == payload.source_store_id
        and row.target_store_id == payload.target_store_id
        and row.quantity == payload.quantity
        and row.source_inventory_version == payload.source_inventory_version
        and row.target_inventory_version == payload.target_inventory_version
    )


def create_app(session_factory: sessionmaker[Session] | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        factory: sessionmaker[Session] = _app.state.session_factory
        with factory() as probe:
            engine = probe.get_bind()
        ErpBase.metadata.create_all(engine)
        if os.getenv("MOCK_ERP_SEED_ON_STARTUP", "1") != "0":
            _seed_if_empty(factory)
        yield

    app = FastAPI(title="Mock ERP", version="0.1.0", lifespan=lifespan)
    if session_factory is None:
        url = os.getenv("MOCK_ERP_DATABASE_URL", "")
        if not url:
            raise RuntimeError("MOCK_ERP_DATABASE_URL is not set")
        engine = create_engine(
            url.replace("postgresql://", "postgresql+psycopg://", 1),
            pool_pre_ping=True,
        )
        session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    app.state.session_factory = session_factory

    def get_session() -> Iterator[Session]:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    @app.exception_handler(Problem)
    async def problem_handler(request: Request, exc: Problem) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "type": "about:blank",
                "title": exc.code.title().replace("_", " "),
                "status": exc.status_code,
                "code": exc.code,
                "detail": exc.detail,
            },
            media_type="application/problem+json",
        )

    @app.get("/health/live")
    def health_live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    def health_ready(session: Annotated[Session, Depends(get_session)]) -> Any:
        try:
            session.execute(select(func.count()).select_from(StoreRow)).scalar_one()
        except Exception:
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "checks": {"database": "unavailable"}},
            )
        return {"status": "ready", "checks": {"database": "ok"}}

    @app.get("/erp/products/{sku}", response_model=ProductResponse)
    def get_product(
        sku: str, session: Annotated[Session, Depends(get_session)]
    ) -> ProductRow:
        row = session.get(ProductRow, sku)
        if row is None:
            raise Problem(404, "NOT_FOUND", f"product {sku} not found")
        return row

    @app.get("/erp/stores", response_model=list[StoreResponse])
    def list_stores(
        session: Annotated[Session, Depends(get_session)],
    ) -> list[StoreRow]:
        return list(session.scalars(select(StoreRow).order_by(StoreRow.store_id)).all())

    @app.get("/erp/stores/{store_id}", response_model=StoreResponse)
    def get_store(
        store_id: str, session: Annotated[Session, Depends(get_session)]
    ) -> StoreRow:
        row = session.get(StoreRow, store_id)
        if row is None:
            raise Problem(404, "NOT_FOUND", f"store {store_id} not found")
        return row

    @app.get("/erp/inventory", response_model=list[InventoryResponse])
    def list_inventory(
        sku: str,
        store_ids: str,
        session: Annotated[Session, Depends(get_session)],
    ) -> list[dict[str, Any]]:
        ids = [s.strip() for s in store_ids.split(",") if s.strip()]
        if not ids or len(ids) > 10:
            raise Problem(422, "VALIDATION_ERROR", "store_ids must contain 1..10 ids")
        rows = session.execute(
            select(InventoryRow, StoreRow.region)
            .join(StoreRow, StoreRow.store_id == InventoryRow.store_id)
            .where(InventoryRow.sku == sku, InventoryRow.store_id.in_(ids))
            .order_by(InventoryRow.store_id)
        ).all()
        return [
            {
                "store_id": inv.store_id,
                "region": region,
                "sku": inv.sku,
                "available_units": inv.available_units,
                "inventory_version": inv.inventory_version,
                "as_of": inv.as_of,
            }
            for inv, region in rows
        ]

    @app.get("/erp/sales", response_model=list[SalesResponse])
    def list_sales(
        store_id: str,
        start: date,
        end: date,
        session: Annotated[Session, Depends(get_session)],
        sku: str | None = None,
    ) -> list[DailySalesRow]:
        stmt = (
            select(DailySalesRow)
            .where(
                DailySalesRow.store_id == store_id,
                DailySalesRow.business_date >= start,
                DailySalesRow.business_date <= end,
            )
            .order_by(DailySalesRow.business_date, DailySalesRow.sku)
        )
        if sku is not None:
            stmt = stmt.where(DailySalesRow.sku == sku)
        return list(session.scalars(stmt).all())

    @app.get("/erp/orders/{order_id}", response_model=OrderResponse)
    def get_order(
        order_id: str, session: Annotated[Session, Depends(get_session)]
    ) -> OrderRow:
        row = session.get(OrderRow, order_id)
        if row is None:
            raise Problem(404, "NOT_FOUND", f"order {order_id} not found")
        return row

    @app.get(
        "/erp/transfer-requests/by-key/{operation_key}", response_model=TransferResponse
    )
    def get_by_key(
        operation_key: str, session: Annotated[Session, Depends(get_session)]
    ) -> TransferResponse:
        row = session.scalars(
            select(TransferRequestRow).where(
                TransferRequestRow.operation_key == operation_key
            )
        ).first()
        if row is None:
            raise Problem(
                404,
                "NOT_FOUND",
                f"no transfer request for operation_key {operation_key}",
            )
        return _to_response(row)

    @app.post(
        "/erp/transfer-requests", response_model=TransferResponse, status_code=201
    )
    def create_transfer(
        payload: TransferCreateRequest,
        session: Annotated[Session, Depends(get_session)],
    ) -> TransferResponse | JSONResponse:
        if payload.source_store_id == payload.target_store_id:
            raise Problem(
                422, "VALIDATION_ERROR", "source and target stores must differ"
            )

        existing = session.scalars(
            select(TransferRequestRow).where(
                TransferRequestRow.operation_key == payload.operation_key
            )
        ).first()
        if existing is not None:
            if _same_payload(existing, payload):
                return JSONResponse(
                    status_code=200,
                    content=_to_response(existing, deduplicated=True).model_dump(
                        mode="json"
                    ),
                )
            raise Problem(
                409,
                "OPERATION_KEY_CONFLICT",
                "operation_key already used with a different payload",
            )

        # Lock both inventory rows in deterministic (store_id) order.
        stores_sorted = sorted([payload.source_store_id, payload.target_store_id])
        inventory_rows = {
            row.store_id: row
            for row in session.scalars(
                select(InventoryRow)
                .where(
                    InventoryRow.sku == payload.sku,
                    InventoryRow.store_id.in_(stores_sorted),
                )
                .order_by(InventoryRow.store_id)
                .with_for_update()
            ).all()
        }
        source = inventory_rows.get(payload.source_store_id)
        target = inventory_rows.get(payload.target_store_id)
        if source is None or target is None:
            raise Problem(404, "NOT_FOUND", "inventory row not found for sku/store")
        if (
            source.inventory_version != payload.source_inventory_version
            or target.inventory_version != payload.target_inventory_version
        ):
            raise Problem(
                409,
                "STALE_INVENTORY_VERSION",
                "expected inventory versions do not match current versions",
            )
        row = TransferRequestRow(
            request_id=f"TRQ-{uuid.uuid4().hex}",
            operation_key=payload.operation_key,
            payload_hash=payload.payload_hash,
            sku=payload.sku,
            source_store_id=payload.source_store_id,
            target_store_id=payload.target_store_id,
            quantity=payload.quantity,
            source_inventory_version=payload.source_inventory_version,
            target_inventory_version=payload.target_inventory_version,
            status=OPEN_STATUS,
        )
        session.add(row)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()
            raced = session.scalars(
                select(TransferRequestRow).where(
                    TransferRequestRow.operation_key == payload.operation_key
                )
            ).first()
            if raced is not None and _same_payload(raced, payload):
                return JSONResponse(
                    status_code=200,
                    content=_to_response(raced, deduplicated=True).model_dump(
                        mode="json"
                    ),
                )
            if raced is not None:
                raise Problem(
                    409,
                    "OPERATION_KEY_CONFLICT",
                    "operation_key already used with a different payload",
                ) from None
            raise Problem(
                409,
                "OPEN_REQUEST_EXISTS",
                "an OPEN transfer request already exists for this sku/source/target",
            ) from None
        session.commit()
        response = _to_response(row)
        return response

    return app
