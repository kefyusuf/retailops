import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import type { ProposalRef, RunDetail } from "../api/client";
import { finding, proposal, run, transfer } from "../test/fixtures";
import RunProgress from "./RunProgress.vue";

const approved = {
  decision: "APPROVED",
  approver_id: "manager-ist",
  decided_at: "2026-12-22T17:20:05.123456Z",
};

function mounted(detail: RunDetail) {
  return mount(RunProgress, { props: { run: detail } });
}

function render(status: string, overrides: Partial<ProposalRef>, outcome: string | null = null) {
  return mounted(run({ status, outcome, findings: [transfer()], proposals: [proposal(overrides)] })).text();
}

describe("RunProgress", () => {
  it("shows only the analysis for a run without a proposal", () => {
    const wrapper = mounted(run({ findings: [finding("inventory_risk", {})] }));
    expect(wrapper.findAll("li")).toHaveLength(1);
    expect(wrapper.text()).toContain("Analysis finished");
  });

  it("says that no manager was asked when the policy check stopped the transfer", () => {
    const policy = finding("policy_decision", { decision: "not_eligible" });
    const text = mounted(run({ findings: [transfer(), policy] })).text();
    expect(text).toContain("Stopped by the policy check");
    expect(text).not.toContain("Waiting");
  });

  it.each([
    ["PENDING", "Waiting to start"],
    ["RUNNING", "Analysis is running"],
    ["CANCELLED", "Run cancelled"],
    ["FAILED", "Analysis failed"],
  ])("explains a %s run without findings", (status, expected) => {
    expect(mounted(run({ status, outcome: null })).text()).toContain(expected);
  });

  it("shows the approver, the time and the request number", () => {
    const text = render("COMPLETED", {
      status: "EXECUTED",
      decision: approved,
      transfer: { status: "VERIFIED", request_id: "tr_42" },
    });
    expect(text).toContain("Approved by manager-ist");
    expect(text).toMatch(/2[23] Dec 2026/);
    expect(text).toContain("Request number: tr_42");
    expect(text).toContain("does not move stock");
  });

  it("shows the deadline while a manager must decide", () => {
    const text = render("WAITING_FOR_APPROVAL", {});
    expect(text).toContain("Waiting for a manager");
    expect(text).toMatch(/before 2[23] Dec 2026/);
    expect(text).toContain("Created only after approval");
  });

  it.each([
    ["FAILED", "EXPIRED", "expired without a decision"],
    ["CANCELLED", "SUPERSEDED", "closed without a decision"],
  ])("explains a %s run with an %s proposal", (runStatus, status, expected) => {
    const text = render(runStatus, { status });
    expect(text).toContain(expected);
    expect(text).not.toContain("ERP request");
  });

  it("shows who rejected it and nothing about a request", () => {
    const text = render("REJECTED", { status: "REJECTED", decision: { ...approved, decision: "REJECTED" } });
    expect(text).toContain("Rejected by manager-ist");
    expect(text).not.toContain("Request number");
    expect(text).not.toContain("ERP request");
  });

  it.each([
    ["RUNNING", "APPROVED", null, null, "not been confirmed yet"],
    ["RUNNING", "APPROVED", "SENT", null, "not been confirmed yet"],
    ["RECONCILING", "APPROVED", "RECONCILING", null, "being checked"],
    ["FAILED", "SUPERSEDED", "FAILED", "stale_proposal", "Stock data changed"],
    ["FAILED", "SUPERSEDED", "FAILED", "conflict", "Another open request"],
    ["FAILED", "SUPERSEDED", null, "stale_policy", "policy rules changed"],
    ["FAILED", "SUPERSEDED", null, "digest_mismatch", "No ERP request was confirmed"],
  ])("does not claim a request: run %s, proposal %s, attempt %s, outcome %s", (runStatus, status, attempt, outcome, expected) => {
    const text = render(
      runStatus,
      { status, decision: approved, transfer: attempt ? { status: attempt, request_id: null } : null },
      outcome,
    );
    expect(text).toContain("Approved by manager-ist");
    expect(text).toContain(expected);
    expect(text).not.toContain("Request number");
  });
});
