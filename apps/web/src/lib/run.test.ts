import { describe, expect, it } from "vitest";

import { finding, NAMES, proposal, run, transfer } from "../test/fixtures";
import { formatTime, headline, statusLabel } from "./run";

describe("headline", () => {
  const decline = (relative_change: string | null) =>
    run({ findings: [finding("sales_decline", { sku: "SKU-1042", store_id: "IST-001", relative_change })] });
  const risk = (coverage_days: string | null) =>
    run({ findings: [finding("inventory_risk", { sku: "SKU-1042", store_id: "IST-001", coverage_days })] });

  it.each([
    [run({ findings: [transfer()] }), "Move 26 units of SKU-1042 from South to North"],
    [decline("-1/2"), "Sales of SKU-1042 at North fell by 50%"],
    [decline("1/4"), "Sales of SKU-1042 at North rose by 25%"],
    [decline("0"), "Sales of SKU-1042 at North did not change"],
    [decline(null), "The sales change of SKU-1042 at North could not be calculated"],
    [risk("1/2"), "North has 0.5 days of SKU-1042 left"],
    [risk(null), "The stock coverage of SKU-1042 at North could not be calculated"],
    [run({ status: "PENDING" }), "The request is waiting to start"],
    [run({ status: "RUNNING" }), "The analysis is running"],
    [run({ status: "CANCELLED" }), "The run was cancelled"],
    [run({ status: "FAILED", findings: [finding("error", { code: "X" })] }), "The run could not finish"],
    [run({ findings: [finding("insufficient_evidence", {})] }), "There is not enough information for an answer"],
    [run({ findings: [finding("policy_evidence", { citations: [] })] }), "Related company policies were found"],
    [run(), "The run has no findings"],
  ])("explains run %#", (detail, expected) => {
    expect(headline(detail, NAMES)).toBe(expected);
  });

  it("uses store ids when names are missing", () => {
    expect(headline(run({ findings: [transfer()] }), {})).toContain("from IST-002 to IST-001");
  });

  it.each([
    finding("policy_decision", { decision: "not_eligible", reason_codes: ["quantity_over_limit"] }),
    finding("policy_decision", { decision: "abstain" }),
    finding("policy_abstention", { reason: "no_evidence" }),
    finding("policy_unavailable", {}),
  ])("does not suggest a transfer that the policy check stopped: $type", (policy) => {
    expect(headline(run({ findings: [transfer(), policy] }), NAMES)).toBe(
      "The policy check stopped the move of 26 units of SKU-1042",
    );
  });

  it("keeps the suggestion when the policy search fails only after the proposal", () => {
    const later = run({ findings: [transfer(), finding("policy_unavailable", {})], proposals: [proposal()] });
    expect(headline(later, NAMES)).toBe("Move 26 units of SKU-1042 from South to North");
  });

  it("says that no transfer is suggested when only the rule check answered", () => {
    const decision = finding("policy_decision", { decision: "not_eligible", reason_codes: ["no_recommendation"] });
    const evidence = finding("policy_evidence", { citations: [] });
    expect(headline(run({ findings: [evidence, decision] }), NAMES)).toBe("No transfer is suggested");
  });

  it("does not suggest a transfer that the calculation rejected", () => {
    const rejected = transfer(false);
    rejected.data.suggested_quantity = null;
    expect(headline(run({ findings: [rejected] }), NAMES)).toBe("No transfer is suggested");
  });
});

describe("run text", () => {
  it.each(["PENDING", "RUNNING", "WAITING_FOR_APPROVAL", "RECONCILING", "COMPLETED", "FAILED", "REJECTED", "CANCELLED"])(
    "has a plain label for %s",
    (status) => {
      expect(statusLabel(status).text).toMatch(/^[A-Z][a-zA-Z ]+$/);
      expect(statusLabel(status).text).not.toBe(status);
    },
  );

  it("shows an unknown status as it is", () => {
    expect(statusLabel("PAUSED").text).toBe("PAUSED");
  });

  it("formats a time with its zone", () => {
    expect(formatTime("2026-12-22T17:19:21Z", "UTC")).toBe("22 Dec 2026, 17:19 UTC");
  });
});
