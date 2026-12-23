import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vitest/config";

const api = "http://127.0.0.1:8000";

// These paths are both a screen and an API resource, as in infra/docker/nginx.conf.
const screenOrApi = {
  target: api,
  bypass: ({ url = "", headers }: { url?: string; headers: { accept?: string } }) =>
    /^\/\w+\/?(\?|$)/.test(url) && headers.accept?.includes("text/html") ? "/index.html" : undefined,
};

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      "/health": api,
      "/auth": api,
      "/runs": screenOrApi,
      "/approvals": screenOrApi,
      "/documents": api,
      "/evaluations": screenOrApi,
      "/stores": api,
    },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.ts"],
  },
});
