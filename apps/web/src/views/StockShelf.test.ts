import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import { NAMES, SOURCE, TARGET } from "../test/fixtures";
import StockShelf from "./StockShelf.vue";

function render(overrides = {}) {
  return mount(StockShelf, {
    props: {
      source: SOURCE,
      target: TARGET,
      sourceId: "IST-002",
      targetId: "IST-001",
      quantity: 26,
      salesUntil: "2026-12-06",
      names: NAMES,
      ...overrides,
    },
  });
}

describe("StockShelf", () => {
  it("shows the stock of both stores now and after the move", () => {
    const text = render().text();
    expect(text).toContain("North");
    expect(text).toContain("2 units (0.5 days)");
    expect(text).toContain("28 (7 days)");
    expect(text).toContain("100 units (25 days)");
    expect(text).toContain("74 (18.5 days)");
    expect(text).toContain("6 Dec 2026");
  });

  it("describes each drawing in words", () => {
    const labels = render().findAll('[role="img"]').map((image) => image.attributes("aria-label"));
    expect(labels).toEqual([
      "North has 2 units. The transfer adds 26.",
      "South has 100 units. The transfer takes 26 and leaves 74.",
    ]);
  });

  it("draws both stores to the same scale", () => {
    const widths = render().findAll(".units").map((bar) => bar.attributes("style"));
    expect(widths.map((style) => /width: ([\d.]+)%/.exec(style!)![1])).toEqual(["2", "26", "74", "26"]);
  });

  it("does not invent days when nothing was sold", () => {
    const text = render({ target: { ...TARGET, sold_in_window: 0, days_now: null, days_after: null } }).text();
    expect(text).toContain("2 units (no sales)");
    expect(text).not.toContain("null");
  });
});
