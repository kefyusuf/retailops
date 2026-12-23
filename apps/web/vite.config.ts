import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      "/health": "http://127.0.0.1:8000",
      "/auth": "http://127.0.0.1:8000",
      "/runs": "http://127.0.0.1:8000",
      "/approvals": "http://127.0.0.1:8000",
      "/documents": "http://127.0.0.1:8000",
      "/evaluations": "http://127.0.0.1:8000",
      "/stores": "http://127.0.0.1:8000",
    },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.ts"],
  },
});
