"""Deterministic retail calculations (PRD rules). Exact arithmetic only:
coverage and relative change are ``Fraction`` values, money stays integer minor
units, and no LLM output ever participates in these computations.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from retailops.domain.models import DailySales, InventorySnapshot, Store

WINDOW_DAYS = 7
COVERAGE_FLAG_DAYS = Fraction(3, 1)
DECLINE_THRESHOLD = Fraction(-1, 5)  # flag at <= -20%
MAX_TRANSFER_QUANTITY = 50
SOURCE_MIN_RETAINED_UNITS = 5


CoverageStatus = Literal[
    "ok", "below_threshold", "undefined_zero_sales", "insufficient_evidence"
]


@dataclass(frozen=True, slots=True)
class CoverageResult:
    status: CoverageStatus
    coverage_days: Fraction | None
    observed_days: int


def compute_coverage(
    available_units: int, daily_units: Sequence[int]
) -> CoverageResult:
    """Coverage = current units / mean daily units over 7 complete days."""
    observed = len(daily_units)
    if observed != WINDOW_DAYS:
        return CoverageResult("insufficient_evidence", None, observed)
    total = sum(daily_units)
    if total == 0:
        return CoverageResult("undefined_zero_sales", None, observed)
    coverage = Fraction(available_units * WINDOW_DAYS, total)
    status: CoverageStatus = (
        "below_threshold" if coverage < COVERAGE_FLAG_DAYS else "ok"
    )
    return CoverageResult(status, coverage, observed)


@dataclass(frozen=True, slots=True)
class SalesComparison:
    relative_change: Fraction | None
    declined: bool | None


def compare_sales(previous_units: int, current_units: int) -> SalesComparison:
    """Relative change over equal complete periods; zero previous is undefined."""
    if previous_units == 0:
        return SalesComparison(None, None)
    change = Fraction(current_units - previous_units, previous_units)
    return SalesComparison(change, change <= DECLINE_THRESHOLD)


@dataclass(frozen=True, slots=True)
class StoreStock:
    """Stock of one store before and after a suggested transfer.

    Days are None when nothing was sold in the window.
    """

    units_now: int
    sold_in_window: int
    units_after: int
    days_now: Fraction | None
    days_after: Fraction | None


@dataclass(frozen=True, slots=True)
class TransferRecommendation:
    outcome: Literal["recommend_transfer", "no_transfer"]
    suggested_quantity: int | None
    source_excess: int | None
    target_shortage: int | None
    reason_codes: tuple[str, ...]
    source_stock: StoreStock | None = None
    target_stock: StoreStock | None = None


def _ceil_mean_total(daily_units: Sequence[int]) -> int:
    # ceil(7 * mean) over a complete 7-day window is exactly the window total.
    return sum(daily_units)


def _store_stock(units: int, daily_units: Sequence[int], moved: int) -> StoreStock:
    return StoreStock(
        units_now=units,
        sold_in_window=sum(daily_units),
        units_after=units + moved,
        days_now=compute_coverage(units, daily_units).coverage_days,
        days_after=compute_coverage(units + moved, daily_units).coverage_days,
    )


def calculate_transfer(
    *,
    source_store: Store,
    target_store: Store,
    source_inventory: InventorySnapshot,
    target_inventory: InventorySnapshot,
    source_daily_units: Sequence[int],
    target_daily_units: Sequence[int],
) -> TransferRecommendation:
    """PRD transfer rule. Business-rule failures return ``no_transfer`` with
    reason codes; caller bugs (same store) raise ``ValueError``."""
    if source_store.store_id == target_store.store_id:
        raise ValueError("source and target stores must differ")
    if source_store.region != target_store.region:
        return TransferRecommendation(
            "no_transfer", None, None, None, ("cross_region",)
        )
    if len(source_daily_units) != WINDOW_DAYS or len(target_daily_units) != WINDOW_DAYS:
        return TransferRecommendation(
            "no_transfer", None, None, None, ("insufficient_evidence",)
        )

    reserve = max(_ceil_mean_total(source_daily_units), SOURCE_MIN_RETAINED_UNITS)
    source_excess = source_inventory.available_units - reserve
    target_desired = _ceil_mean_total(target_daily_units)
    target_shortage = target_desired - target_inventory.available_units

    quantity = min(source_excess, target_shortage, MAX_TRANSFER_QUANTITY)
    if quantity <= 0:
        reasons = []
        if source_excess <= 0:
            reasons.append("source_reserve")
        if target_shortage <= 0:
            reasons.append("no_target_shortage")
        return TransferRecommendation(
            "no_transfer", None, source_excess, target_shortage, tuple(reasons)
        )
    return TransferRecommendation(
        "recommend_transfer",
        quantity,
        source_excess,
        target_shortage,
        (),
        source_stock=_store_stock(
            source_inventory.available_units, source_daily_units, -quantity
        ),
        target_stock=_store_stock(
            target_inventory.available_units, target_daily_units, quantity
        ),
    )


@dataclass(frozen=True, slots=True)
class WindowSelection:
    rows: tuple[DailySales, ...]
    missing_dates: tuple[str, ...]


def select_window(
    rows: Sequence[DailySales],
    store_id: str,
    sku: str,
    *,
    end: str,
    days: int = WINDOW_DAYS,
) -> WindowSelection:
    """Select the ``days`` complete business days ending at ``end`` (ISO date).

    Missing calendar days are reported explicitly — a missing row is unknown,
    never treated as zero sales.
    """
    from datetime import date, timedelta

    end_date = date.fromisoformat(end)
    start_date = end_date - timedelta(days=days - 1)
    expected = {start_date + timedelta(days=i) for i in range(days)}
    selected = tuple(
        sorted(
            (
                r
                for r in rows
                if r.store_id == store_id
                and r.sku == sku
                and start_date <= r.business_date <= end_date
            ),
            key=lambda r: r.business_date,
        )
    )
    present = {r.business_date for r in selected}
    missing = tuple(d.isoformat() for d in sorted(expected - present))
    return WindowSelection(selected, missing)
