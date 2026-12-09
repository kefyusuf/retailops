"""Fixture loader reproducibility + golden examples (M1.1 RED)."""

from pathlib import Path

from retailops.domain.calculations import compare_sales, compute_coverage, select_window
from retailops.domain.fixtures import load_fixtures

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures" / "retail"


def test_fixture_dataset_loads_deterministically() -> None:
    first = load_fixtures(FIXTURES)
    second = load_fixtures(FIXTURES)

    assert first == second
    assert len(first.stores) == 4
    assert len(first.products) == 2
    assert len(first.sales) == 112
    assert len(first.inventory) == 8
    assert len(first.orders) == 2


def test_golden_ist001_sku1042_decline_and_coverage() -> None:
    data = load_fixtures(FIXTURES)
    current = select_window(data.sales, "IST-001", "SKU-1042", end="2026-12-06")
    previous = select_window(data.sales, "IST-001", "SKU-1042", end="2026-11-29")

    assert current.missing_dates == ()
    assert sum(r.units for r in current.rows) == 28
    assert sum(r.units for r in previous.rows) == 56

    comparison = compare_sales(
        previous_units=sum(r.units for r in previous.rows),
        current_units=sum(r.units for r in current.rows),
    )
    assert comparison.declined is True

    stock = next(
        i for i in data.inventory if i.store_id == "IST-001" and i.sku == "SKU-1042"
    )
    coverage = compute_coverage(stock.available_units, [r.units for r in current.rows])
    assert str(coverage.coverage_days) == "1/2"


def test_golden_zero_sales_undefined() -> None:
    data = load_fixtures(FIXTURES)
    window = select_window(data.sales, "IST-001", "SKU-2001", end="2026-12-06")

    coverage = compute_coverage(10, [r.units for r in window.rows])
    assert coverage.status == "undefined_zero_sales"
