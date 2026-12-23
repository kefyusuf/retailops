import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createPinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { cancelRun, getRun } from "../api/client";
import { streamRunEvents } from "../lib/sse";
import { finding, run } from "../test/fixtures";
import RunsView from "./RunsView.vue";

vi.mock("../api/client", () => ({
  ApiError: class extends Error {},
  cancelRun: vi.fn(),
  getRun: vi.fn(),
  getRunEvidence: vi.fn(async () => ({ items: [] })),
  listRuns: vi.fn(),
  listStores: vi.fn(async () => []),
}));
vi.mock("../lib/sse", () => ({ streamRunEvents: vi.fn() }));
vi.mock("vue-router", () => ({ useRoute: () => ({ query: { run: "run_1" } }) }));

function serve(status: string) {
  const detail = run({ status, findings: [finding("inventory_risk", {})] });
  vi.mocked(getRun).mockResolvedValue(detail);
  return detail;
}

async function open() {
  const wrapper = mount(RunsView, { global: { plugins: [createPinia()], stubs: { RouterLink: true } } });
  await flushPromises();
  expect(wrapper.text()).toContain("Technical details");
  return wrapper;
}

const cancelButton = (wrapper: VueWrapper) =>
  wrapper.findAll("button").find((button) => button.text() === "Cancel run");

describe("RunsView cancel button", () => {
  beforeEach(() => {
    // The stream stays open unless a test sends an event.
    vi.mocked(streamRunEvents).mockReturnValue(new Promise(() => undefined));
  });

  it.each(["PENDING", "WAITING_FOR_APPROVAL"])("is shown for a %s run", async (status) => {
    serve(status);
    expect(cancelButton(await open())).toBeDefined();
  });

  it.each(["RUNNING", "RECONCILING", "COMPLETED", "FAILED", "REJECTED", "CANCELLED"])(
    "is hidden for a %s run",
    async (status) => {
      serve(status);
      expect(cancelButton(await open())).toBeUndefined();
    },
  );

  it("disappears after the run is cancelled", async () => {
    serve("PENDING");
    const wrapper = await open();
    vi.mocked(cancelRun).mockResolvedValue(serve("CANCELLED"));
    await cancelButton(wrapper)!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Status: CANCELLED");
    expect(cancelButton(wrapper)).toBeUndefined();
  });

  it("disappears when the run finishes while selected", async () => {
    serve("PENDING");
    const wrapper = await open();
    serve("COMPLETED");
    const { onEvent } = vi.mocked(streamRunEvents).mock.lastCall![0];
    onEvent({ id: 2, event: "RUN_COMPLETED", data: {} });
    await flushPromises();
    expect(wrapper.text()).toContain("Status: COMPLETED");
    expect(cancelButton(wrapper)).toBeUndefined();
  });
});

describe("RunsView detail", () => {
  it("keeps ids, the raw status and the event log under technical details", async () => {
    vi.mocked(streamRunEvents).mockReturnValue(new Promise(() => undefined));
    serve("RUNNING");
    const wrapper = await open();
    vi.mocked(streamRunEvents).mock.lastCall![0].onEvent({ id: 1, event: "RUN_STARTED", data: { status: "RUNNING" } });
    await flushPromises();
    const technical = wrapper.get("details.technical").text();
    for (const text of ["run_1", "Status: RUNNING", "ev_inventory_risk", '#1 RUN_STARTED {"status":"RUNNING"}']) {
      expect(technical).toContain(text);
    }
  });
});
