"""Characterize the RetailOps side of the transfer planner comparison."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from unittest import TestCase

from retailops.domain.calculations import calculate_transfer, select_window
from retailops.domain.models import DailySales, InventorySnapshot, Store

AS_OF = date(2026, 12, 1)
OBSERVED_AT = datetime(2026, 12, 1, tzinfo=UTC)
SKU = "SYNTH-001"
SOURCE = "SOURCE"
TARGET = "TARGET"


@dataclass(frozen=True)
class Scenario:
    name: str
    quantity: int | None = 26
    reason: str | None = None
    source_stock: int = 100
    target_stock: int = 2
    target_recent_daily: int = 4
    target_older_daily: int = 4
    missing_target_day: int | None = None
    source_region: str = "R1"
    # RetailAgent-only inputs. RetailOps currently takes no routing policy.
    route_capacity: int = 200
    route_lead_days: int = 1
    allow_cross_region: bool = False


SCENARIOS = (
    Scenario("steady_sales"),
    Scenario("donor_floor", quantity=None, reason="source_reserve", source_stock=28),
    Scenario("limited_route_capacity", route_capacity=10),
    Scenario("arrival_outside_horizon", route_lead_days=7),
    Scenario("missing_older_day", missing_target_day=14),
    Scenario(
        "missing_recent_day",
        quantity=None,
        reason="insufficient_evidence",
        missing_target_day=7,
    ),
    Scenario("recent_demand_increase", target_older_daily=0),
    Scenario(
        "explicit_cross_region_route",
        quantity=None,
        reason="cross_region",
        source_region="R2",
        allow_cross_region=True,
    ),
    Scenario(
        "quantity_above_retailops_cap",
        quantity=50,
        source_stock=500,
        target_stock=0,
        target_recent_daily=20,
        target_older_daily=20,
    ),
)


def _sales(
    store: str, recent: int, older: int, missing: int | None
) -> list[DailySales]:
    return [
        DailySales(
            store, SKU, AS_OF - timedelta(days=day), recent if day <= 7 else older, 0
        )
        for day in range(14, 0, -1)
        if day != missing
    ]


class TestTransferComparison(TestCase):
    def test_current_retailops_contract(self) -> None:
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario.name):
                source = Store(SOURCE, scenario.source_region, SOURCE)
                target = Store(TARGET, "R1", TARGET)
                end = (AS_OF - timedelta(days=1)).isoformat()
                source_window = select_window(
                    _sales(SOURCE, 4, 4, None), SOURCE, SKU, end=end
                )
                target_window = select_window(
                    _sales(
                        TARGET,
                        scenario.target_recent_daily,
                        scenario.target_older_daily,
                        scenario.missing_target_day,
                    ),
                    TARGET,
                    SKU,
                    end=end,
                )
                result = calculate_transfer(
                    source_store=source,
                    target_store=target,
                    source_inventory=InventorySnapshot(
                        SOURCE, SKU, scenario.source_stock, 1, OBSERVED_AT
                    ),
                    target_inventory=InventorySnapshot(
                        TARGET, SKU, scenario.target_stock, 1, OBSERVED_AT
                    ),
                    source_daily_units=[row.units for row in source_window.rows],
                    target_daily_units=[row.units for row in target_window.rows],
                )
                expected_outcome = (
                    "no_transfer" if scenario.quantity is None else "recommend_transfer"
                )
                self.assertEqual(result.outcome, expected_outcome)
                self.assertEqual(result.suggested_quantity, scenario.quantity)
                self.assertEqual(
                    result.reason_codes, (scenario.reason,) if scenario.reason else ()
                )
