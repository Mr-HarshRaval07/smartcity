import { defineConfig } from '@playwright/test'

const onWindows = process.platform === 'win32'
const python = process.env.E2E_PYTHON ?? (onWindows ? '..\\backend\\.venv\\Scripts\\python.exe' : 'python')

export default defineConfig({
  testDir: 'e2e',
  outputDir: '.e2e-results',
  // The tests share one database and one request limit, so they run in order.
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 10_000 },
  reporter: 'list',
  use: {
    baseURL: 'http://localhost:8123',
    // Uses the installed Chrome. In GitHub Actions, Playwright's own Chromium.
    channel: process.env.CI ? undefined : 'chrome',
    screenshot: 'only-on-failure',
    // A stuck step fails with its line number, instead of using up the whole test's time.
    actionTimeout: 15_000,
    navigationTimeout: 15_000,
  },
  webServer: {
    command: `${python} e2e/serve.py`,
    url: 'http://localhost:8123/api/health/',
    timeout: 60_000,
    stderr: 'ignore', // Every request is in .e2e/server.log.
  },
})
