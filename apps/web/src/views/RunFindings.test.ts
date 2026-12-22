import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import type { EvidenceRecord, Finding } from "../api/client";
import RunFindings from "./RunFindings.vue";

function finding(type: string, data: Record<string, unknown>, hypothesis = false): Finding {
  return { evidence_id: `ev_${type}`, type, hypothesis, data, evidence_ids: [] };
}

function record(id: string, sourceId: string, payload: Record<string, unknown>): EvidenceRecord {
  return { evidence_id: id, source_type: "tool", source_id: sourceId, observed_at: "2026-12-09T12:00:00Z", payload };
}

function render(findings: Finding[], evidence: EvidenceRecord[] = []) {
  return mount(RunFindings, { props: { findings, evidence, status: "COMPLETED" } });
}

describe("RunFindings", () => {
  it("shows stock coverage in days", () => {
    const text = render([
      finding("inventory_risk", {
        store_id: "IST-001",
        sku: "SKU-1042",
        available_units: 2,
        coverage_days: "1/2",
        coverage_status: "ok",
      }),
    ]).text();
    expect(text).toContain("0.5 days");
    expect(text).toContain("2 units");
    expect(text).toContain("ev_inventory_risk");
    expect(text).not.toContain("Hypothesis");
  });

  it("does not invent a coverage figure when there is none", () => {
    const text = render([
      finding("inventory_risk", {
        store_id: "IST-001",
        sku: "SKU-1042",
        available_units: 2,
        coverage_days: null,
        coverage_status: "zero_demand",
      }),
    ]).text();
    expect(text).toContain("could not be calculated");
    expect(text).toContain("zero_demand");
  });

  it("shows a decline and marks its interpretation as a hypothesis", () => {
    const wrapper = render([
      finding(
        "sales_decline",
        {
          store_id: "IST-001",
          sku: "SKU-1042",
          current_units: 28,
          previous_units: 56,
          relative_change: "-1/2",
          declined: true,
          complete: true,
          interpretation: "Causation is not established.",
        },
        true,
      ),
    ]);
    expect(wrapper.text()).toContain("-50%");
    expect(wrapper.text()).toContain("28 units");
    expect(wrapper.get(".hypothesis").text()).toBe("Hypothesis: Causation is not established.");
  });

  it("warns when the compared sales data is incomplete", () => {
    const text = render([
      finding("sales_decline", {
        store_id: "IST-001",
        sku: "SKU-1042",
        current_units: 0,
        previous_units: 0,
        relative_change: null,
        complete: false,
      }),
    ]).text();
    expect(text).toContain("change could not be calculated");
    expect(text).toContain("incomplete");
  });

  it("lists the tool results behind a finding", () => {
    const wrapper = render(
      [{ ...finding("new_kind", {}), evidence_ids: ["ev_stock", "ev_failed"] }],
      [
        record("ev_stock", "get_store_inventory", {
          result_code: "OK",
          data_as_of: "2026-12-07T09:00:00Z",
          arguments: { sku: "SKU-1042" },
          result: { rows: [{ available_units: 2 }] },
        }),
        record("ev_failed", "get_sales_metrics", { result_code: "TIMEOUT", data_as_of: null, result: null }),
        record("ev_other", "get_order_status", { result_code: "OK" }),
      ],
    );
    const sources = wrapper.findAll("details");
    expect(sources).toHaveLength(2);
    expect(sources[0]!.get("summary").text()).toBe("Stock query, data as of 2026-12-07");
    expect(sources[0]!.text()).toContain('"available_units": 2');
    expect(sources[0]!.text()).toContain("ev_stock");
    expect(sources[1]!.get("summary").text()).toBe("Sales query, failed (TIMEOUT)");
  });

  it("shows no sources when a finding has none", () => {
    expect(render([finding("error", { code: "PLANNER_FAILED" })]).find("details").exists()).toBe(false);
  });

  it("says so when a finished run has no findings", () => {
    expect(render([]).text()).toContain("No findings were recorded");
  });

  it("falls back to the type name for an unknown finding", () => {
    expect(render([finding("new_kind", {})]).text()).toContain("new_kind");
  });
});
