import { describe, expect, it } from "vitest";

import { formatDays, formatPercentChange } from "./ratio";

describe("ratio formatting", () => {
  it("formats exact fractions and whole numbers", () => {
    expect(formatDays("1/2")).toBe("0.5 days");
    expect(formatDays("25")).toBe("25 days");
    expect(formatDays("1")).toBe("1 day");
    expect(formatPercentChange("-1/3")).toBe("-33.3%");
    expect(formatPercentChange("1/4")).toBe("+25%");
    expect(formatPercentChange("0")).toBe("0%");
  });

  it("returns null for missing or malformed values", () => {
    expect(formatDays(null)).toBeNull();
    expect(formatDays("1/0")).toBeNull();
    expect(formatPercentChange("n/a")).toBeNull();
  });
});
