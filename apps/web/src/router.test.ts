import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { router } from "./router";
import { useAuthStore } from "./store/auth";
import LoginView from "./views/LoginView.vue";

vi.mock("./api/client", async (original) => ({
  ...(await original<object>()),
  login: vi.fn(async () => ({ access_token: "t", user_id: "someone", role: "analyst", regions: ["IST"] })),
}));

async function signIn() {
  const wrapper = mount(LoginView, { global: { plugins: [router] } });
  await wrapper.get("form").trigger("submit");
  await flushPromises();
}

describe("sign-in", () => {
  beforeEach(() => setActivePinia(createPinia()));

  it("returns to the page that was opened, but only once", async () => {
    await router.push("/runs?run=run_1");
    expect(router.currentRoute.value.name).toBe("login");
    await signIn();
    expect(router.currentRoute.value.fullPath).toBe("/runs?run=run_1");

    useAuthStore().clear();
    await router.push("/login");
    await signIn();
    expect(router.currentRoute.value.fullPath).toBe("/");
  });
});
