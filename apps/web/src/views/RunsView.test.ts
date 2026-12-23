import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { createPinia } from "pinia";

import RunsView from "./RunsView.vue";

vi.mock("../api/client", () => {
  class ApiError extends Error {
    status = 503;
    code = "DATABASE_NOT_CONFIGURED";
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
    listStores: vi.fn(async () => []),
    listRuns: vi.fn(async () => {
      throw new ApiError(503, "DATABASE_NOT_CONFIGURED", "database unavailable");
    }),
  };
});

vi.mock("vue-router", () => ({ useRoute: () => ({ query: {} }) }));

describe("RunsView", () => {
  it("shows API errors instead of a blank list", async () => {
    const wrapper = mount(RunsView, { global: { plugins: [createPinia()] } });
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toContain("database unavailable");
  });
});
