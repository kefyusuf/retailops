import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { createPinia } from "pinia";

import RunsView from "./RunsView.vue";

vi.mock("../api/client", () => ({
  listRuns: vi.fn(async () => {
    throw { status: 503, code: "DATABASE_NOT_CONFIGURED", detail: "database unavailable" };
  }),
  streamRunEvents: vi.fn(),
}));

describe("RunsView", () => {
  it("shows API errors instead of a blank list", async () => {
    const wrapper = mount(RunsView, { global: { plugins: [createPinia()] } });
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toContain("database unavailable");
  });
});
