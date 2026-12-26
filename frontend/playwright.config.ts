import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end tests against the real stack: the production build (vite preview, which proxies
 * /api like the dev server) -> FastAPI -> PostgreSQL. The dev server is not used because it
 * reloads the page when it first optimizes a lazily loaded dependency.
 *
 * The tests need an ingested and enriched database (the dev profile is enough). They start
 * the API and the web server unless something already listens on their ports. Point them at
 * another deployment with E2E_BASE_URL (servers are then not started).
 */
const external = process.env.E2E_BASE_URL
const backend = new URL('../backend', import.meta.url).pathname

export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: process.env.CI ? 1 : 2,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: external ?? 'http://localhost:4173',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: external
    ? undefined
    : [
        {
          command: 'uv run uvicorn app.main:app --port 8000',
          cwd: backend,
          env: { HF_HOME: `${backend}/../.local/hf`, HF_HUB_OFFLINE: '1', TRIALGRAPH_LOG_LEVEL: 'WARNING' },
          url: 'http://localhost:8000/ready',
          reuseExistingServer: true,
          timeout: 120_000,
        },
        {
          command: 'npm run build && npm run preview -- --port 4173 --strictPort',
          url: 'http://localhost:4173',
          reuseExistingServer: true,
          timeout: 120_000,
        },
      ],
})
