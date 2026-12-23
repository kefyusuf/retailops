import { flushPromises, mount, RouterLinkStub } from "@vue/test-utils";
import { createPinia } from "pinia";
import { describe, expect, it, vi } from "vitest";

import { useAuthStore } from "../store/auth";
import { NAMES, SOURCE, TARGET } from "../test/fixtures";
import ApprovalsView from "./ApprovalsView.vue";

const proposal = {
  proposal_id: "prop_1",
  run_id: "run_1",
  proposer_id: "analyst-ist",
  payload: {
    schema_version: 1,
    sku: "SKU-1042",
    source_store_id: "IST-002",
    target_store_id: "IST-001",
    quantity: 26,
    source_inventory_version: 1,
    target_inventory_version: 1,
    policy_version: "rules-v1",
  },
  payload_hash: "a".repeat(64),
  status: "PENDING",
  expires_at: "2026-12-09T13:00:00Z",
  stock: { source: SOURCE, target: TARGET, sales_until: "2026-12-06" },
};

vi.mock("../api/client", () => {
  class ApiError extends Error {
    status = 409;
    code = "CONFLICT";
    detail = "";
    constructor(status: number, code: string, detail: string) {
      super(detail);
      this.status = status;
      this.code = code;
      this.detail = detail;
    }
  }
  return {
    ApiError,
    listApprovals: vi.fn(async () => [proposal]),
    listStores: vi.fn(async () => Object.entries(NAMES).map(([store_id, name]) => ({ store_id, name }))),
    decideApproval: vi.fn(async () => ({
      proposal_id: "prop_1",
      decision: "APPROVED",
      payload_hash: "a".repeat(64),
      approver_id: "manager-ist",
      decided_at: "2026-12-09T12:30:00Z",
      run_id: "run_1",
      dispatch_generation: 2,
    })),
  };
});

import { ApiError, decideApproval, listApprovals, type Proposal } from "../api/client";

function mountAs(role: string) {
  const pinia = createPinia();
  const auth = useAuthStore(pinia);
  auth.token = "token";
  auth.userId = role === "manager" ? "manager-ist" : "analyst-ist";
  auth.role = role;
  auth.regions = ["IST"];
  return mount(ApprovalsView, { global: { plugins: [pinia], stubs: { RouterLink: RouterLinkStub } } });
}

describe("ApprovalsView", () => {
  it("hides approval actions from analysts", async () => {
    const wrapper = mountAs("analyst");
    await flushPromises();
    expect(wrapper.findAll("button")).toHaveLength(0);
    // The API allows only managers to list approvals.
    expect(listApprovals).not.toHaveBeenCalled();
  });

  it("shows what the decision is based on", async () => {
    const wrapper = mountAs("manager");
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("Move 26 units of SKU-1042 from South to North");
    expect(text).toContain("2 units (0.5 days)");
    expect(text).toContain("analyst-ist");
    expect(text).toContain("rules-v1");
    expect(text).toContain("a".repeat(64));
  });

  it("says when the stock figures of an older proposal are missing", async () => {
    vi.mocked(listApprovals).mockResolvedValueOnce([{ ...proposal, stock: null } as Proposal]);
    const wrapper = mountAs("manager");
    await flushPromises();
    expect(wrapper.text()).toContain("stock figures of this request were not stored");
    expect(wrapper.text()).toContain("Approve transfer");
  });

  it("confirms the decision", async () => {
    const wrapper = mountAs("manager");
    await flushPromises();
    vi.mocked(listApprovals).mockResolvedValueOnce([]);
    await wrapper.findAll("button").find((b) => b.text() === "Reject transfer")!.trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="status"]').text()).toContain("Transfer rejected");
  });

  it("manager approves with the bound payload hash", async () => {
    const wrapper = mountAs("manager");
    await flushPromises();
    const button = wrapper.findAll("button").find((b) => b.text() === "Approve transfer");
    expect(button).toBeDefined();
    await button!.trigger("click");
    expect(decideApproval).toHaveBeenCalledWith("prop_1", "APPROVED", "a".repeat(64));
  });

  it("shows conflict errors from the API", async () => {
    vi.mocked(decideApproval).mockRejectedValueOnce(
      new ApiError(409, "CONFLICT", "proposal was already decided concurrently"),
    );
    const wrapper = mountAs("manager");
    await flushPromises();
    const button = wrapper.findAll("button").find((b) => b.text() === "Approve transfer");
    await button!.trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toContain("already decided");
  });
});
