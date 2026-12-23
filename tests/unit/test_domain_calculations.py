"""Deterministic retail calculations (PRD business rules, M1.1 RED)."""

from datetime import UTC, date
from fractions import Fraction

import pytest
from retailops.domain.calculations import (
    StoreStock,
    calculate_transfer,
    compare_sales,
    compute_coverage,
)
from retailops.domain.models import DailySales, InventorySnapshot, Store


def sales(
    units: list[int], store: str = "IST-001", sku: str = "SKU-1042"
) -> list[DailySales]:
    return [
        DailySales(
            store_id=store,
            sku=sku,
            business_date=date(2026, 11, 30 + i) if i < 2 else date(2026, 12, i - 1),
            units=u,
            net_sales_minor=u * 10000,
        )
        for i, u in enumerate(units)
    ]


def test_coverage_golden_half_day() -> None:
    result = compute_coverage(available_units=2, daily_units=[4] * 7)
    assert result.coverage_days == Fraction(1, 2)
    assert result.status == "below_threshold"


def test_coverage_ok_above_threshold() -> None:
    result = compute_coverage(available_units=100, daily_units=[28] + [0] * 6)
    assert result.coverage_days == Fraction(25, 1)
    assert result.status == "ok"


def test_coverage_zero_sales_is_undefined_not_infinite() -> None:
    result = compute_coverage(available_units=10, daily_units=[0] * 7)
    assert result.coverage_days is None
    assert result.status == "undefined_zero_sales"


def test_coverage_missing_days_is_insufficient_evidence() -> None:
    result = compute_coverage(available_units=10, daily_units=[4] * 6)
    assert result.coverage_days is None
    assert result.status == "insufficient_evidence"
    assert result.observed_days == 6


def test_coverage_threshold_boundary_exactly_three_days_is_ok() -> None:
    result = compute_coverage(available_units=12, daily_units=[4] * 7)
    assert result.coverage_days == Fraction(3, 1)
    assert result.status == "ok"


def test_compare_sales_decline_flagged_at_minus_20_percent() -> None:
    result = compare_sales(previous_units=50, current_units=40)
    assert result.relative_change == Fraction(-1, 5)
    assert result.declined is True


def test_compare_sales_small_decline_not_flagged() -> None:
    result = compare_sales(previous_units=100, current_units=90)
    assert result.relative_change == Fraction(-1, 10)
    assert result.declined is False


def test_compare_sales_zero_previous_is_undefined() -> None:
    result = compare_sales(previous_units=0, current_units=5)
    assert result.relative_change is None
    assert result.declined is None


def _store(store_id: str, region: str) -> Store:
    return Store(store_id=store_id, region=region, name=store_id)


def _inventory(store: str, units: int) -> InventorySnapshot:
    from datetime import datetime

    return InventorySnapshot(
        store_id=store,
        sku="SKU-1042",
        available_units=units,
        inventory_version=1,
        as_of=datetime(2026, 12, 7, 9, 0, tzinfo=UTC),
    )


def test_transfer_golden_quantity_26() -> None:
    result = calculate_transfer(
        source_store=_store("IST-002", "IST"),
        target_store=_store("IST-001", "IST"),
        source_inventory=_inventory("IST-002", 100),
        target_inventory=_inventory("IST-001", 2),
        source_daily_units=[4] * 7,
        target_daily_units=[4] * 7,
    )
    assert result.outcome == "recommend_transfer"
    assert result.suggested_quantity == 26
    assert result.source_excess == 72
    assert result.target_shortage == 26
    assert result.source_stock == StoreStock(
        units_now=100,
        sold_in_window=28,
        units_after=74,
        days_now=Fraction(25),
        days_after=Fraction(37, 2),
    )
    assert result.target_stock == StoreStock(
        units_now=2,
        sold_in_window=28,
        units_after=28,
        days_now=Fraction(1, 2),
        days_after=Fraction(7),
    )


def test_transfer_stock_days_are_undefined_without_sales() -> None:
    result = calculate_transfer(
        source_store=_store("IST-002", "IST"),
        target_store=_store("IST-001", "IST"),
        source_inventory=_inventory("IST-002", 100),
        target_inventory=_inventory("IST-001", 2),
        source_daily_units=[0] * 7,
        target_daily_units=[4] * 7,
    )
    assert result.source_stock is not None
    assert result.source_stock.units_after == 74
    assert result.source_stock.days_now is None
    assert result.source_stock.days_after is None


def test_transfer_capped_at_50_and_source_retains_reserve() -> None:
    result = calculate_transfer(
        source_store=_store("IST-002", "IST"),
        target_store=_store("IST-001", "IST"),
        source_inventory=_inventory("IST-002", 500),
        target_inventory=_inventory("IST-001", 0),
        source_daily_units=[1] * 7,
        target_daily_units=[20] * 7,
    )
    assert result.suggested_quantity == 50


def test_transfer_cross_region_rejected() -> None:
    result = calculate_transfer(
        source_store=_store("ANK-001", "ANK"),
        target_store=_store("IST-001", "IST"),
        source_inventory=_inventory("ANK-001", 100),
        target_inventory=_inventory("IST-001", 2),
        source_daily_units=[4] * 7,
        target_daily_units=[4] * 7,
    )
    assert result.outcome == "no_transfer"
    assert "cross_region" in result.reason_codes


def test_transfer_missing_sales_evidence_is_no_transfer() -> None:
    result = calculate_transfer(
        source_store=_store("IST-002", "IST"),
        target_store=_store("IST-001", "IST"),
        source_inventory=_inventory("IST-002", 100),
        target_inventory=_inventory("IST-001", 2),
        source_daily_units=[4] * 6,
        target_daily_units=[4] * 7,
    )
    assert result.outcome == "no_transfer"
    assert "insufficient_evidence" in result.reason_codes


def test_transfer_same_store_is_programming_error() -> None:
    with pytest.raises(ValueError):
        calculate_transfer(
            source_store=_store("IST-001", "IST"),
            target_store=_store("IST-001", "IST"),
            source_inventory=_inventory("IST-001", 100),
            target_inventory=_inventory("IST-001", 2),
            source_daily_units=[4] * 7,
            target_daily_units=[4] * 7,
        )


def test_integer_money_rejects_float_and_negative() -> None:
    with pytest.raises((TypeError, ValueError)):
        DailySales(
            store_id="IST-001",
            sku="SKU-1042",
            business_date=date(2026, 12, 1),
            units=1,
            net_sales_minor=99.5,  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError):
        DailySales(
            store_id="IST-001",
            sku="SKU-1042",
            business_date=date(2026, 12, 1),
            units=-1,
            net_sales_minor=0,
        )
