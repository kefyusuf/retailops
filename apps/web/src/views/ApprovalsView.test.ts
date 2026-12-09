import { flushPromises, mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import { describe, expect, it, vi } from "vitest";

import { useAuthStore } from "../store/auth";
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

import { ApiError, decideApproval } from "../api/client";

function mountAs(role: string) {
  const pinia = createPinia();
  const wrapper = mount(ApprovalsView, { global: { plugins: [pinia] } });
  const auth = useAuthStore();
  auth.token = "token";
  auth.userId = role === "manager" ? "manager-ist" : "analyst-ist";
  auth.role = role;
  auth.regions = ["IST"];
  return wrapper;
}

describe("ApprovalsView", () => {
  it("hides approval actions from analysts", async () => {
    const wrapper = mountAs("analyst");
    await flushPromises();
    expect(wrapper.text()).not.toContain("Approve");
  });

  it("manager approves with the bound payload hash", async () => {
    const wrapper = mountAs("manager");
    await flushPromises();
    const button = wrapper.findAll("button").find((b) => b.text() === "Approve");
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
    const button = wrapper.findAll("button").find((b) => b.text() === "Approve");
    await button!.trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toContain("already decided");
  });
});
