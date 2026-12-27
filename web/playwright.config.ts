import { defineConfig, devices } from "@playwright/test";
import { REAL_SITE } from "./e2e/real-site.mjs";

const port = process.env.PORT ?? "3107";
const chrome = devices["Desktop Chrome"];

// The same tests run on the app (FastAPI on an invented league) and on the hosted copy of that league (saved answers, no
// server). On the author's machine they also run on the results site (make real-site), which is not in the repo.
export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [
    { name: "app", use: { ...chrome, baseURL: `http://127.0.0.1:${port}/` } },
    { name: "hosted", use: { ...chrome, baseURL: "http://127.0.0.1:4173/landfall/" } },
    ...(REAL_SITE ? [{ name: "real", use: { ...chrome, baseURL: "http://127.0.0.1:4173/real/" } }] : []),
  ],
  webServer: [
    { command: "make -C .. demo-synthetic", env: { PORT: port }, url: `http://127.0.0.1:${port}/api/demo/views`, reuseExistingServer: true, timeout: 300_000 },
    { command: "node e2e/serve-site.mjs", url: "http://127.0.0.1:4173/landfall/", reuseExistingServer: !process.env.CI },
  ],
});
