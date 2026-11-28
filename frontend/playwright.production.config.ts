import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  testMatch: "production.spec.ts",
  workers: 1,
  use: { baseURL: "http://localhost:3000", ...devices["Desktop Chrome"] },
});
