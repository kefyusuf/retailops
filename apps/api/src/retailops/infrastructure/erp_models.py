"""Mock ERP schema (DATA-MODEL, ERP-owned tables).

The mock ERP service owns these tables in its own database; the main application
never mutates them directly. Constraints enforce the DATA-MODEL invariants in
PostgreSQL itself (PKs, nonnegative checks, transfer-request uniqueness), not
only in application validation.
"""

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class ErpBase(DeclarativeBase):
    pass


class StoreRow(ErpBase):
    __tablename__ = "stores"

    store_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    region: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Europe/Istanbul"
    )


class ProductRow(ErpBase):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("unit_price_minor >= 0", name="unit_price_nonnegative"),
    )

    sku: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    category: Mapped[str] = mapped_column(String(128), nullable=False)
    unit_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)


class InventoryRow(ErpBase):
    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("available_units >= 0", name="available_units_nonnegative"),
        CheckConstraint("inventory_version >= 1", name="inventory_version_positive"),
    )

    store_id: Mapped[str] = mapped_column(
        ForeignKey("stores.store_id"), primary_key=True
    )
    sku: Mapped[str] = mapped_column(ForeignKey("products.sku"), primary_key=True)
    available_units: Mapped[int] = mapped_column(Integer, nullable=False)
    inventory_version: Mapped[int] = mapped_column(Integer, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DailySalesRow(ErpBase):
    __tablename__ = "daily_sales"
    __table_args__ = (
        CheckConstraint("units >= 0", name="units_nonnegative"),
        CheckConstraint("net_sales_minor >= 0", name="net_sales_nonnegative"),
    )

    store_id: Mapped[str] = mapped_column(
        ForeignKey("stores.store_id"), primary_key=True
    )
    sku: Mapped[str] = mapped_column(ForeignKey("products.sku"), primary_key=True)
    business_date: Mapped[date] = mapped_column(Date, primary_key=True)
    units: Mapped[int] = mapped_column(Integer, nullable=False)
    net_sales_minor: Mapped[int] = mapped_column(Integer, nullable=False)


class OrderRow(ErpBase):
    __tablename__ = "orders"

    order_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    store_id: Mapped[str] = mapped_column(ForeignKey("stores.store_id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class TransferRequestRow(ErpBase):
    """Mock ERP transfer *request* record. Creating it moves no stock."""

    __tablename__ = "transfer_requests"
    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 50", name="quantity_range"),
        CheckConstraint(
            "source_store_id <> target_store_id", name="source_target_differ"
        ),
        Index(
            "uq_open_transfer_per_sku_route",
            "sku",
            "source_store_id",
            "target_store_id",
            unique=True,
            postgresql_where=text("status = 'OPEN'"),
        ),
    )

    request_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    operation_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    sku: Mapped[str] = mapped_column(ForeignKey("products.sku"), nullable=False)
    source_store_id: Mapped[str] = mapped_column(
        ForeignKey("stores.store_id"), nullable=False
    )
    target_store_id: Mapped[str] = mapped_column(
        ForeignKey("stores.store_id"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    source_inventory_version: Mapped[int] = mapped_column(Integer, nullable=False)
    target_inventory_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
