"""Typed retail domain records.

Invariants enforced at construction (PRD business rules): unit counts and money
are nonnegative integers (money in minor units — floating point is rejected),
inventory versions are positive. Frozen dataclasses keep records immutable;
persistence mapping lives in ``infrastructure``.
"""

from dataclasses import dataclass
from datetime import date, datetime


def _require_nonnegative_int(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field} must be an int, got {type(value).__name__}")
    if value < 0:
        raise ValueError(f"{field} must be >= 0, got {value}")
    return value


@dataclass(frozen=True, slots=True)
class Store:
    store_id: str
    region: str
    name: str
    timezone: str = "Europe/Istanbul"

    def __post_init__(self) -> None:
        if not self.store_id or not self.region:
            raise ValueError("store_id and region must be non-empty")


@dataclass(frozen=True, slots=True)
class Product:
    sku: str
    name: str
    category: str
    unit_price_minor: int

    def __post_init__(self) -> None:
        _require_nonnegative_int(self.unit_price_minor, "unit_price_minor")
        if not self.sku:
            raise ValueError("sku must be non-empty")


@dataclass(frozen=True, slots=True)
class InventorySnapshot:
    store_id: str
    sku: str
    available_units: int
    inventory_version: int
    as_of: datetime

    def __post_init__(self) -> None:
        _require_nonnegative_int(self.available_units, "available_units")
        if (
            isinstance(self.inventory_version, bool)
            or not isinstance(self.inventory_version, int)
            or self.inventory_version < 1
        ):
            raise ValueError("inventory_version must be a positive int")


@dataclass(frozen=True, slots=True)
class DailySales:
    store_id: str
    sku: str
    business_date: date
    units: int
    net_sales_minor: int

    def __post_init__(self) -> None:
        _require_nonnegative_int(self.units, "units")
        _require_nonnegative_int(self.net_sales_minor, "net_sales_minor")
        if isinstance(self.business_date, datetime):
            raise TypeError("business_date must be a date, not a datetime")


@dataclass(frozen=True, slots=True)
class Order:
    order_id: str
    store_id: str
    status: str
    updated_at: datetime
