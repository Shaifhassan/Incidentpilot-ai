import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  testMatch: "integration.spec.ts",
  workers: 1,
  timeout: 90000,
  use: {
    baseURL: "http://127.0.0.1:5174",
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
  },
  webServer: [
    {
      command: "node scripts/integration-server.mjs",
      url: "http://127.0.0.1:18080/health",
      timeout: 120000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5174",
      url: "http://127.0.0.1:5174",
      env: {
        VITE_API_BASE_URL: "http://127.0.0.1:18080",
        VITE_BETTER_AUTH_URL: "http://127.0.0.1:18080",
        VITE_ENABLE_MOCK_API: "false",
      },
    },
  ],
});
