"""Strict typed arguments/outputs for the nine registered tools.

Arguments are strict (no coercion, no unknown fields) per TOOL-CONTRACT.
Outputs are serialized to plain dicts at the gateway boundary for evidence
storage; money remains integer minor units and ratios are exact strings.
"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

# Strict schema (unknown fields forbidden, bounds enforced) with normal scalar
# parsing: model JSON supplies dates/numbers as strings/numbers to be validated.
_STRICT = ConfigDict(extra="forbid")


class GetProductArgs(BaseModel):
    model_config = _STRICT
    sku: str = Field(min_length=1, max_length=64)


class GetStoreInventoryArgs(BaseModel):
    model_config = _STRICT
    store_ids: list[str] = Field(min_length=1, max_length=10)
    sku: str = Field(min_length=1, max_length=64)


class GetSalesMetricsArgs(BaseModel):
    model_config = _STRICT
    store_ids: list[str] = Field(min_length=1, max_length=10)
    sku: str | None = None
    start_date: date
    end_date: date


class CompareStoreSalesArgs(BaseModel):
    model_config = _STRICT
    store_ids: list[str] = Field(min_length=1, max_length=10)
    sku: str | None = None
    current_start: date
    current_end: date


class GetOrderStatusArgs(BaseModel):
    model_config = _STRICT
    order_id: str = Field(min_length=1, max_length=64)


class SearchCompanyPoliciesArgs(BaseModel):
    model_config = _STRICT
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=5)


class CalculateStockTransferArgs(BaseModel):
    model_config = _STRICT
    sku: str = Field(min_length=1, max_length=64)
    source_store_id: str = Field(min_length=1, max_length=32)
    target_store_id: str = Field(min_length=1, max_length=32)


class CreateTransferRequestArgs(BaseModel):
    model_config = _STRICT
    operation_key: str = Field(min_length=1, max_length=128)
    payload_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    sku: str = Field(min_length=1, max_length=64)
    source_store_id: str = Field(min_length=1, max_length=32)
    target_store_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(ge=1, le=50)
    source_inventory_version: int = Field(ge=1)
    target_inventory_version: int = Field(ge=1)


class GetTransferStatusArgs(BaseModel):
    model_config = _STRICT
    operation_key: str = Field(min_length=1, max_length=128)


# ---- Outputs (serialized at the gateway boundary) ----


class ProductResult(BaseModel):
    sku: str
    name: str
    category: str
    unit_price_minor: int


class InventoryRowOut(BaseModel):
    store_id: str
    region: str
    sku: str
    available_units: int
    inventory_version: int
    as_of: datetime


class InventoryResult(BaseModel):
    rows: list[InventoryRowOut]


class DailyTotal(BaseModel):
    business_date: date
    units: int
    net_sales_minor: int


class StoreSalesMetrics(BaseModel):
    store_id: str
    sku: str | None
    start_date: date
    end_date: date
    total_units: int
    total_net_sales_minor: int
    complete: bool
    missing_dates: list[date]
    daily: list[DailyTotal]


class SalesMetricsResult(BaseModel):
    stores: list[StoreSalesMetrics]


class StoreComparison(BaseModel):
    store_id: str
    sku: str | None
    current_units: int
    previous_units: int
    relative_change: str | None
    declined: bool | None
    complete: bool


class ComparisonResult(BaseModel):
    stores: list[StoreComparison]


class OrderResult(BaseModel):
    order_id: str
    store_id: str
    status: str
    updated_at: datetime


class StoreStockResult(BaseModel):
    units_now: int
    sold_in_window: int
    units_after: int
    # Exact ratios such as "1/2"; null when nothing was sold.
    days_now: str | None
    days_after: str | None


class TransferCalculationResult(BaseModel):
    sku: str
    source_store_id: str
    target_store_id: str
    outcome: str
    suggested_quantity: int | None
    source_excess: int | None
    target_shortage: int | None
    reason_codes: list[str]
    source_inventory_version: int
    target_inventory_version: int
    window_end: date
    window_start: date
    source_stock: StoreStockResult | None
    target_stock: StoreStockResult | None


class CitationOut(BaseModel):
    document_id: str
    policy_key: str
    revision: int
    chunk_id: str
    heading_path: str
    anchor: str
    excerpt: str
    content_sha256: str
    score: float
    rank: int


class SearchPoliciesResult(BaseModel):
    citations: list[CitationOut]
    abstained: bool
    abstain_reason: str | None = None


class TransferStatusResult(BaseModel):
    found: bool
    operation_key: str
    status: str | None = None
    request_id: str | None = None
    payload_hash: str | None = None
