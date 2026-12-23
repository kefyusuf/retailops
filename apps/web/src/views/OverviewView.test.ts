import { flushPromises, mount, RouterLinkStub } from "@vue/test-utils";
import { createPinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getEvaluations, getRun, listApprovals, listRuns, type EvaluationReport, type Proposal, type RunDetail } from "../api/client";
import { useAuthStore } from "../store/auth";
import { finding, NAMES, proposal, run, transfer } from "../test/fixtures";
import OverviewView from "./OverviewView.vue";

vi.mock("../api/client", () => ({
  ApiError: class extends Error {},
  getEvaluations: vi.fn(),
  getHealth: vi.fn(async () => ({ status: "ready", checks: { database: "ok" } })),
  getRun: vi.fn(),
  listApprovals: vi.fn(),
  listRuns: vi.fn(),
  listStores: vi.fn(async () => Object.entries(NAMES).map(([store_id, name]) => ({ store_id, name }))),
}));

const report = {
  report_date: "2026-12-22-v0.3.0",
  measurement_kind: "fake-provider deterministic oracle (not live quality)",
  gates: [{ status: "PASS" }, { status: "FAIL" }],
} as unknown as EvaluationReport;

async function open(role: string, details: RunDetail[], missing = "") {
  vi.mocked(listRuns).mockResolvedValue({ items: details, next_cursor: null });
  vi.mocked(getRun).mockImplementation(async (id) => {
    if (id === missing) throw new Error("down");
    return details.find((d) => d.run_id === id)!;
  });
  const pinia = createPinia();
  useAuthStore(pinia).setSession("t", "someone", role, ["IST"]);
  const wrapper = mount(OverviewView, { global: { plugins: [pinia], stubs: { RouterLink: RouterLinkStub } } });
  await flushPromises();
  return wrapper;
}

describe("OverviewView", () => {
  beforeEach(() => {
    vi.mocked(getEvaluations).mockResolvedValue(report);
    vi.mocked(listApprovals).mockReset().mockResolvedValue([]);
  });

  it("leads with the latest transfer suggestion and lists recent runs", async () => {
    const wrapper = await open("analyst", [
      run({ run_id: "run_2", findings: [finding("error", {})], status: "FAILED" }),
      run({ status: "WAITING_FOR_APPROVAL", findings: [transfer()], proposals: [proposal()] }),
    ]);
    expect(wrapper.get("h1").text()).toBe("North has 0.5 days of SKU-1042 left");
    expect(wrapper.text()).toContain("100 units (25 days)");
    expect(wrapper.findAll("tbody tr")).toHaveLength(2);
    expect(wrapper.text()).toContain("Waiting for approval");
    expect(listApprovals).not.toHaveBeenCalled();
  });

  it("does not present a finished transfer as open", async () => {
    const wrapper = await open("analyst", [
      run({ outcome: "transfer_requested", findings: [transfer()], proposals: [proposal({ status: "EXECUTED" })] }),
    ]);
    expect(wrapper.get("h1").text()).toBe("26 units of SKU-1042 are requested for North");
    expect(wrapper.text()).toContain("does not move stock");
  });

  it("shows that a suggestion was rejected", async () => {
    const wrapper = await open("analyst", [
      run({ status: "REJECTED", findings: [transfer()], proposals: [proposal({ status: "REJECTED" })] }),
    ]);
    expect(wrapper.get(".hero").text()).toContain("Rejected");
  });

  it("tells a new user how to start", async () => {
    const wrapper = await open("analyst", []);
    expect(wrapper.get("h1").text()).toBe("Start your first run");
    expect(wrapper.findAllComponents(RouterLinkStub).some((l) => l.props("to") === "/workspace")).toBe(true);
  });

  it("shows a manager how many transfers wait for a decision", async () => {
    vi.mocked(listApprovals).mockResolvedValue([{}, {}] as Proposal[]);
    const wrapper = await open("manager", []);
    expect(wrapper.get("h1").text()).toBe("2 transfers need your decision");
  });

  it("counts the quality gates and says what they do not measure", async () => {
    const text = (await open("analyst", [])).text();
    expect(text).toContain("1 of 2 quality gates pass");
    expect(text).toContain("not measure the quality of a live model");
  });

  it("keeps the runs when one detail cannot be loaded", async () => {
    // The second run is listed but its detail is missing.
    const listed = [run(), run({ run_id: "run_gone" })];
    const wrapper = await open("analyst", listed, "run_gone");
    expect(wrapper.findAll("tbody tr")).toHaveLength(2);
  });
});
