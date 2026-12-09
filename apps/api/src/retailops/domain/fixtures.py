"""Deterministic fixture loader for ``fixtures/retail`` (seed v1).

Loads and validates the synthetic dataset into typed domain records with
duplicate-key rejection. Ordering is fully deterministic (sorted by business
keys) so tests and seeding are reproducible.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from retailops.domain.models import DailySales, InventorySnapshot, Order, Product, Store


@dataclass(frozen=True, slots=True)
class FixtureUser:
    user_id: str
    role: str
    regions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FixtureDataset:
    stores: tuple[Store, ...]
    products: tuple[Product, ...]
    inventory: tuple[InventorySnapshot, ...]
    sales: tuple[DailySales, ...]
    orders: tuple[Order, ...]
    users: tuple[FixtureUser, ...] = ()


def _load_json(path: Path) -> list[dict[str, object]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON array")
    return data


def _int_field(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} must be an integer in fixtures, got {value!r}")
    return value


def _str_list(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{field} must be a list of strings in fixtures")
    return tuple(value)


def _parse_datetime(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"expected ISO datetime string, got {type(value).__name__}")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def load_fixtures(root: Path) -> FixtureDataset:
    stores = tuple(
        sorted(
            (
                Store(
                    store_id=str(r["store_id"]),
                    region=str(r["region"]),
                    name=str(r["name"]),
                )
                for r in _load_json(root / "stores.json")
            ),
            key=lambda s: s.store_id,
        )
    )
    products = tuple(
        sorted(
            (
                Product(
                    sku=str(r["sku"]),
                    name=str(r["name"]),
                    category=str(r["category"]),
                    unit_price_minor=_int_field(
                        r["unit_price_minor"], "unit_price_minor"
                    ),
                )
                for r in _load_json(root / "products.json")
            ),
            key=lambda p: p.sku,
        )
    )
    inventory = tuple(
        sorted(
            (
                InventorySnapshot(
                    store_id=str(r["store_id"]),
                    sku=str(r["sku"]),
                    available_units=_int_field(r["available_units"], "available_units"),
                    inventory_version=_int_field(
                        r["inventory_version"], "inventory_version"
                    ),
                    as_of=_parse_datetime(r["as_of"]),
                )
                for r in _load_json(root / "inventory.json")
            ),
            key=lambda i: (i.store_id, i.sku),
        )
    )
    sales = tuple(
        sorted(
            (
                DailySales(
                    store_id=str(r["store_id"]),
                    sku=str(r["sku"]),
                    business_date=date.fromisoformat(str(r["business_date"])),
                    units=_int_field(r["units"], "units"),
                    net_sales_minor=_int_field(r["net_sales_minor"], "net_sales_minor"),
                )
                for r in _load_json(root / "sales.json")
            ),
            key=lambda s: (s.store_id, s.sku, s.business_date),
        )
    )
    orders = tuple(
        sorted(
            (
                Order(
                    order_id=str(r["order_id"]),
                    store_id=str(r["store_id"]),
                    status=str(r["status"]),
                    updated_at=_parse_datetime(r["updated_at"]),
                )
                for r in _load_json(root / "orders.json")
            ),
            key=lambda o: o.order_id,
        )
    )

    def _require_unique(keys: list[object], label: str) -> None:
        if len(keys) != len(set(keys)):
            raise ValueError(f"duplicate {label} in fixtures")

    _require_unique([s.store_id for s in stores], "store_id")
    _require_unique([p.sku for p in products], "sku")
    _require_unique([(i.store_id, i.sku) for i in inventory], "inventory key")
    _require_unique([(s.store_id, s.sku, s.business_date) for s in sales], "sales key")
    _require_unique([o.order_id for o in orders], "order_id")

    users_path = root / "users.json"
    users: tuple[FixtureUser, ...] = ()
    if users_path.is_file():
        users = tuple(
            sorted(
                (
                    FixtureUser(
                        user_id=str(r["user_id"]),
                        role=str(r["role"]),
                        regions=_str_list(r["regions"], "regions"),
                    )
                    for r in _load_json(users_path)
                ),
                key=lambda u: u.user_id,
            )
        )
        _require_unique([u.user_id for u in users], "user_id")

    return FixtureDataset(stores, products, inventory, sales, orders, users)
