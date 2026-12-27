import { defineConfig, devices } from "@playwright/test";
import { existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { API, SITE } from "./tests/where";

/* Two kinds of tests. tests/lib needs neither a browser nor a server. tests/screens uses the real site and the real
   server, without an AI and without the search model, so it costs nothing and gives the same answer every time.

     npm test                 both
     npm test -- tests/lib    only the quick ones

   Servers that already run on the two ports are used as they are. */

const ci = !!process.env.CI;
const own = "/opt/pw-browsers/chromium";                       // where some machines keep their browser

export default defineConfig({
  testDir: "./tests",
  outputDir: "./test-results",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: true,
  forbidOnly: ci,
  // A test that fails once and passes the second time has found something. The second run is there for its recording.
  retries: ci ? 1 : 0,
  failOnFlakyTests: ci,
  workers: ci ? 2 : 3,
  reporter: ci ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: SITE,
    locale: "en-IN",
    timezoneId: "Asia/Kolkata",
    actionTimeout: 12_000,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    launchOptions: existsSync(own) ? { executablePath: own } : {},
  },
  projects: [
    { name: "lib", testMatch: "lib/*.spec.ts" },
    { name: "computer", testMatch: "screens/*.spec.ts", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } } },
    { name: "phone", testMatch: "screens/pages.spec.ts", use: devices["Pixel 7"] },
  ],
  webServer: process.argv.some((a) => /tests\/lib|--list/.test(a)) ? undefined : [
    {
      command: `${process.env.PYTHON ?? "python"} -m uvicorn api:app --host 127.0.0.1 --port ${new URL(API).port}`,
      cwd: "../backend",
      url: `${API}/api/ai/status`,
      env: { EMBEDDINGS: "off", LAW_WATCH: "off", ADMIN_KEY: "only-for-tests", LIBRARY_DIR: process.env.LIBRARY_DIR ?? join(tmpdir(), "ipo-setu-tests") },
      reuseExistingServer: !ci,
      timeout: 90_000,
    },
    {
      // What the container runs: the built site, not the development server.
      command: "node .next/standalone/server.js",
      url: SITE,
      env: { PORT: new URL(SITE).port, HOSTNAME: "127.0.0.1" },
      reuseExistingServer: !ci,
      timeout: 60_000,
    },
  ],
});
