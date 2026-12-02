import { defineConfig, devices } from "@playwright/test";

// End-to-end tests: the built interface in a real browser, served by the real gateway, which
// starts the real core. Chromium stands for the window on Windows, WebKit for the one on the Mac.
export default defineConfig({
  testDir: "tests",
  workers: 1,
  fullyParallel: false,
  retries: 0,
  forbidOnly: true,
  reporter: "list",
  timeout: 60_000,
  use: { trace: "off" },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "webkit", use: { ...devices["Desktop Safari"] } },
  ],
});
