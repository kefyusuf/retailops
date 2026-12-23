import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createPinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { cancelRun, getRun, listRuns, type RunDetail } from "../api/client";
import { streamRunEvents } from "../lib/sse";
import RunsView from "./RunsView.vue";

vi.mock("../api/client", () => ({
  ApiError: class extends Error {},
  cancelRun: vi.fn(),
  getRun: vi.fn(),
  getRunEvidence: vi.fn(async () => ({ items: [] })),
  listRuns: vi.fn(),
}));
vi.mock("../lib/sse", () => ({ streamRunEvents: vi.fn() }));
vi.mock("vue-router", () => ({ useRoute: () => ({ query: {} }) }));

function serve(status: string) {
  const run = { run_id: "run_1", status, findings: [], proposals: [] } as unknown as RunDetail;
  vi.mocked(getRun).mockResolvedValue(run);
  vi.mocked(listRuns).mockResolvedValue({ items: [run], next_cursor: null });
  return run;
}

async function open() {
  const wrapper = mount(RunsView, { global: { plugins: [createPinia()] } });
  await flushPromises();
  expect(wrapper.text()).toContain("Run detail");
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
    expect(wrapper.text()).toContain("run_1 · CANCELLED");
    expect(cancelButton(wrapper)).toBeUndefined();
  });

  it("disappears when the run finishes while selected", async () => {
    serve("PENDING");
    const wrapper = await open();
    serve("COMPLETED");
    const { onEvent } = vi.mocked(streamRunEvents).mock.lastCall![0];
    onEvent({ id: 2, event: "RUN_COMPLETED", data: {} });
    await flushPromises();
    expect(wrapper.text()).toContain("run_1 · COMPLETED");
    expect(cancelButton(wrapper)).toBeUndefined();
  });
});
