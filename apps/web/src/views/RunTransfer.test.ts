import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import type { ProposalRef } from "../api/client";
import RunTransfer from "./RunTransfer.vue";

const approved = {
  decision: "APPROVED",
  approver_id: "manager-ist",
  decided_at: "2026-12-22T17:20:05.123456Z",
};

function render(proposal: Partial<ProposalRef>) {
  const full: ProposalRef = {
    proposal_id: "prop_1",
    status: "PENDING",
    decision: null,
    transfer: null,
    ...proposal,
  };
  return mount(RunTransfer, { props: { proposals: [full] } }).text();
}

describe("RunTransfer", () => {
  it("shows nothing for a run without a proposal", () => {
    expect(mount(RunTransfer, { props: { proposals: [] } }).find("section").exists()).toBe(false);
  });

  it("shows the approver, the time and the request number", () => {
    const text = render({
      status: "EXECUTED",
      decision: approved,
      transfer: { status: "VERIFIED", request_id: "tr_42" },
    });
    expect(text).toContain("Transfer request");
    expect(text).toContain("Approved by manager-ist on 2026-12-22 17:20 UTC");
    expect(text).toContain("Request number: tr_42");
    expect(text).toContain("does not move stock");
  });

  it.each([
    ["PENDING", "Waiting for a manager's decision"],
    ["EXPIRED", "expired without a decision"],
    ["SUPERSEDED", "closed without a decision"],
  ])("explains a %s proposal without a decision", (status, expected) => {
    const text = render({ status });
    expect(text).toContain(expected);
    expect(text).not.toContain("Request number");
  });

  it("shows who rejected it and nothing about a request", () => {
    const text = render({ status: "REJECTED", decision: { ...approved, decision: "REJECTED" } });
    expect(text).toContain("Rejected by manager-ist on 2026-12-22 17:20 UTC");
    expect(text).not.toContain("Request number");
    expect(text).not.toContain("ERP");
  });

  it.each([
    ["APPROVED", null, "has not been confirmed yet"],
    ["APPROVED", "SENT", "has not been confirmed yet"],
    ["APPROVED", "RECONCILING", "being checked"],
    ["SUPERSEDED", "FAILED", "failed"],
    ["SUPERSEDED", null, "failed"],
  ])("does not claim a request for %s with attempt %s", (status, attempt, expected) => {
    const text = render({
      status,
      decision: approved,
      transfer: attempt ? { status: attempt, request_id: null } : null,
    });
    expect(text).toContain("Approved by manager-ist");
    expect(text).toContain(expected);
    expect(text).not.toContain("Request number");
  });
});
