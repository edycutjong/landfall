import { defineConfig, devices } from "@playwright/test";

const port = process.env.PORT ?? "3107";
const chrome = devices["Desktop Chrome"];

// The same tests run three times: on the app (FastAPI on an invented league), on the hosted copy of that league (saved
// answers, no server), and on the hosted front page with the results derived from GRID data.
export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [
    { name: "app", use: { ...chrome, baseURL: `http://127.0.0.1:${port}/` } },
    { name: "hosted", use: { ...chrome, baseURL: "http://127.0.0.1:4173/landfall/synthetic/" } },
    { name: "real", use: { ...chrome, baseURL: "http://127.0.0.1:4173/landfall/" } },
  ],
  webServer: [
    { command: "make -C .. demo-synthetic", env: { PORT: port }, url: `http://127.0.0.1:${port}/api/demo/views`, reuseExistingServer: true, timeout: 300_000 },
    { command: "node e2e/serve-site.mjs", url: "http://127.0.0.1:4173/landfall/", reuseExistingServer: !process.env.CI },
  ],
});
