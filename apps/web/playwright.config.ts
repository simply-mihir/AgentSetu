import { defineConfig, devices } from '@playwright/test'
import { API_ENV, API_PORT, WEB_PORT } from './e2e/helpers'

const web = `http://localhost:${WEB_PORT}`

/**
 * Starts its own API and web app on separate ports, with an empty database and
 * simulated payments. API_ENV keeps the tests away from real services.
 */
export default defineConfig({
  testDir: './e2e',
  // CI has no graphics card, so 3D takes most of its processor: one test at a time, with more time.
  timeout: process.env.CI ? 90_000 : 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: process.env.CI ? 1 : 4,
  retries: process.env.CI ? 1 : 0, // a retry is reported as "flaky", not hidden
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  // The 3D scenes never rest, so a trace with pictures would store 60 of them a second. And tests draw all their
  // windows at once, where a browser rests the hidden ones. So only the tests that say MOVING see the scenes move.
  use: { baseURL: web, contextOptions: { reducedMotion: 'reduce' }, trace: { mode: 'retain-on-failure', screenshots: false }, screenshot: 'only-on-failure' },
  projects: [{
    name: 'chromium',
    // PLAYWRIGHT_CHANNEL=chrome uses the Chrome that is already installed.
    use: { ...devices['Desktop Chrome'], channel: process.env.PLAYWRIGHT_CHANNEL },
  }],
  webServer: [
    {
      command: `${process.env.PYTHON || 'python'} -m uvicorn main:app --port ${API_PORT}`,
      cwd: '../../services/api',
      stderr: process.env.CI ? 'pipe' : 'ignore', // the API logs every request
      url: `http://localhost:${API_PORT}/ready`,
      env: API_ENV,
    },
    {
      command: `npm run build && npx next start -p ${WEB_PORT}`,
      url: web,
      timeout: 240_000,
      env: { NEXT_PUBLIC_API_URL: `http://localhost:${API_PORT}`, NEXT_TELEMETRY_DISABLED: '1', NEXT_PUBLIC_API_SLEEPS: '1' },
    },
  ],
})
