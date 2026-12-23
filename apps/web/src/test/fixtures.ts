import type { Finding, ProposalRef, RunDetail, StoreStock } from "../api/client";

export const NAMES = { "IST-001": "North", "IST-002": "South" };

export const SOURCE: StoreStock = {
  units_now: 100,
  sold_in_window: 28,
  units_after: 74,
  days_now: "25",
  days_after: "37/2",
};
export const TARGET: StoreStock = {
  units_now: 2,
  sold_in_window: 28,
  units_after: 28,
  days_now: "1/2",
  days_after: "7",
};

export function finding(type: string, data: Record<string, unknown>, hypothesis = false): Finding {
  return { evidence_id: `ev_${type}`, type, hypothesis, data, evidence_ids: [] };
}

export function transfer(stock = true): Finding {
  return finding("proposal_candidate", {
    sku: "SKU-1042",
    source_store_id: "IST-002",
    target_store_id: "IST-001",
    suggested_quantity: 26,
    window_end: "2026-12-06",
    ...(stock ? { source_stock: SOURCE, target_stock: TARGET } : {}),
  });
}

export function proposal(overrides: Partial<ProposalRef> = {}): ProposalRef {
  return {
    proposal_id: "prop_1",
    status: "PENDING",
    expires_at: "2026-12-22T17:49:00Z",
    decision: null,
    transfer: null,
    ...overrides,
  };
}

export function run(overrides: Partial<RunDetail> = {}): RunDetail {
  return {
    run_id: "run_1",
    status: "COMPLETED",
    outcome: "completed",
    request_text: "Transfer SKU-1042 from IST-002 to IST-001",
    request_digest: null,
    created_at: "2026-12-22T17:19:21Z",
    findings: [],
    proposals: [],
    ...overrides,
  };
}
