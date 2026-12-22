import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import type { Finding } from "../api/client";
import RunFindings from "./RunFindings.vue";

function finding(type: string, data: Record<string, unknown>, hypothesis = false): Finding {
  return { evidence_id: `ev_${type}`, type, hypothesis, data };
}

function render(findings: Finding[]) {
  return mount(RunFindings, { props: { findings, status: "COMPLETED" } });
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

  it("says so when a finished run has no findings", () => {
    expect(render([]).text()).toContain("No findings were recorded");
  });

  it("falls back to the type name for an unknown finding", () => {
    expect(render([finding("new_kind", {})]).text()).toContain("new_kind");
  });
});
