import { defineConfig, devices } from "@playwright/test";

import type { AppOptions } from "./e2e/fixtures";

/**
 * Browser tests (`pnpm test:e2e`): the built web app plus the real API on made-up data
 * (apps/api/tests/e2e_server.py), on their own ports, so a running Docker stack and its
 * database are never touched. Uses the installed Google Chrome; no browser download.
 */
const WEB_PORT = 3100;
const API_PORT = 8100;
const api = `http://127.0.0.1:${API_PORT}`;

const phone = {
  ...devices["Pixel 7"],
  viewport: { width: 375, height: 812 },
  channel: "chrome",
};
const desktop = { ...devices["Desktop Chrome"], channel: "chrome" };
// Safari's engine (WebKit), at iPhone size: `pnpm exec playwright install webkit` once.
const iphone = { ...devices["iPhone 15"], viewport: { width: 375, height: 812 } };

export default defineConfig<AppOptions>({
  testDir: "./e2e",
  outputDir: "./.playwright/results",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  // A retry in CI records a trace; the run still reports the test as flaky.
  retries: process.env.CI ? 1 : 0,
  workers: process.env.CI ? 2 : 4,
  reporter: process.env.CI
    ? [["github"], ["html", { open: "never", outputFolder: ".playwright/report" }]]
    : "list",
  use: { baseURL: `http://localhost:${WEB_PORT}`, trace: "on-first-retry" },
  projects: [
    { name: "en-desktop", use: { ...desktop, appLocale: "en", locale: "en-US" } },
    { name: "he-desktop", use: { ...desktop, appLocale: "he", locale: "he-IL" } },
    { name: "en-phone", use: { ...phone, appLocale: "en", locale: "en-US" } },
    { name: "he-phone", use: { ...phone, appLocale: "he", locale: "he-IL" } },
    { name: "en-iphone", use: { ...iphone, appLocale: "en", locale: "en-US" } },
    { name: "he-iphone", use: { ...iphone, appLocale: "he", locale: "he-IL" } },
  ],
  webServer: [
    {
      command: `uv run python -m tests.e2e_server --port ${API_PORT}`,
      cwd: "../api",
      url: `${api}/health`,
      reuseExistingServer: false,
    },
    {
      // The API address is baked in at build time, so the tests need their own build.
      command: `pnpm build && pnpm start --port ${WEB_PORT}`,
      env: { API_INTERNAL_URL: api, NEXT_TELEMETRY_DISABLED: "1" },
      url: `http://localhost:${WEB_PORT}/en`,
      timeout: 180_000,
      reuseExistingServer: false,
    },
  ],
});
