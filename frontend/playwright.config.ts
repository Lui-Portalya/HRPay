import { defineConfig, devices } from "@playwright/test";

// Ports are distinct from the dev servers (3000/8000) so e2e never touches dev data.
const WEB = 3100;
const API = 8100;
const BIN = process.env.HRPAY_BACKEND_BIN ?? ".venv/bin";
// The offline Linux target ships Chrome; Playwright browser downloads are never attempted.
// Set PLAYWRIGHT_BROWSER_CHANNEL="" to use Playwright's own bundled Chromium instead.
const channel = process.env.PLAYWRIGHT_BROWSER_CHANNEL ?? "chrome";

export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: true,
  workers: 2,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never" }]],
  timeout: 45_000,
  use: {
    baseURL: `http://localhost:${WEB}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    locale: "en-US",
  },
  projects: [{ name: "chrome", use: { ...devices["Desktop Chrome"], ...(channel ? { channel } : {}) } }],
  webServer: [
    {
      cwd: "../backend",
      command: `sh -c "rm -rf .data/e2e.db .data/e2e.db-wal .data/e2e.db-shm .data/e2e-files && ${BIN}/alembic upgrade head && ${BIN}/python -m app.seed --reset && ${BIN}/uvicorn app.main:app --port ${API}"`,
      url: `http://127.0.0.1:${API}/api/health`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        HRPAY_ENV: "test",
        HRPAY_DATABASE_URL: "sqlite:///./.data/e2e.db",
        HRPAY_SECRET_KEY: "e2e-secret-key-0123456789-abcdefghijkl",
        HRPAY_EXPOSE_LINKS: "true",
        HRPAY_STORAGE_DIR: "./.data/e2e-files",
        HRPAY_LOGIN_MAX_ATTEMPTS: "50",
      },
    },
    {
      // Production build by default (closest to real use, no dev-mode hydration races).
      // E2E_DEV=1 uses `next dev` for a faster edit loop.
      command: process.env.E2E_DEV
        ? `npx next dev -p ${WEB}`
        : `sh -c "npx next build && npx next start -p ${WEB}"`,
      url: `http://localhost:${WEB}/login`,
      reuseExistingServer: false,
      timeout: 240_000,
      env: {
        API_ORIGIN: `http://127.0.0.1:${API}`,
        NEXT_TELEMETRY_DISABLED: "1",
        NEXT_DIST_DIR: ".next-e2e",
      },
    },
  ],
});
