import { defineConfig, devices } from "@playwright/test";

// Real-browser tests. They need a built UI (npm run build), Python deps installed and a Chromium download
// (npx playwright install chromium). The server starts with a throwaway database and relaxed rate limits.
export default defineConfig({
  testDir: "e2e",
  timeout: 30_000,
  retries: process.env.CI ? 1 : 0,
  use: { baseURL: "http://localhost:8000", trace: "retain-on-failure" },
  projects: [{ name: "desktop", use: { ...devices["Desktop Chrome"] } }, { name: "mobile", use: { ...devices["Pixel 5"] } }],
  webServer: {
    command: "python -m uvicorn app.main:app --port 8000",
    cwd: "..",
    url: "http://localhost:8000/api/health",
    reuseExistingServer: !process.env.CI,
    env: { QF_DB: "/tmp/qf-e2e.db", QF_COOKIE_SECURE: "0", QF_RATE_PER_MIN: "1000", QF_AUTH_RATE_PER_MIN: "1000", QF_DAILY_LLM_CALLS: "100000", ANTHROPIC_API_KEY: "" },
  },
});
