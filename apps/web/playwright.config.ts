import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig, devices } from '@playwright/test'
import { API_PORT, MAIL_DIR, WEB_PORT } from './e2e/helpers'

const web = `http://localhost:${WEB_PORT}`
const database = join(tmpdir(), `agentsetu-e2e-${process.pid}.db`)

/**
 * Starts its own API and web app on separate ports, with an empty database and
 * simulated payments. Every service from services/api/.env is overridden here,
 * so the tests can never touch a real database, payment account or inbox.
 */
export default defineConfig({
  testDir: './e2e',
  // CI has no graphics card, so the 3D orb takes most of its processor: one test at a time, with more time.
  timeout: process.env.CI ? 90_000 : 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: process.env.CI ? 1 : 4,
  retries: process.env.CI ? 1 : 0, // a retry is reported as "flaky", not hidden
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: web, trace: 'retain-on-failure', screenshot: 'only-on-failure' },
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
      env: {
        APP_MODE: 'demo', ENVIRONMENT: 'test', TESTING: '1', SECRET_KEY: 'only-for-browser-tests-never-used-elsewhere',
        DATABASE_URL: `sqlite:///${database}`, REDIS_URL: '', SENTRY_DSN: '',
        RAZORPAY_KEY_ID: '', RAZORPAY_KEY_SECRET: '', RAZORPAY_WEBHOOK_SECRET: '',
        OPENAI_API_KEY: 'sk-demo', OPENAI_BASE_URL: '',
        SMTP_HOST: '', EMAIL_FILE_DIR: MAIL_DIR,
        FRONTEND_URL: web, BASE_URL: `http://localhost:${API_PORT}`, CORS_ORIGINS: web,
      },
    },
    {
      command: `npm run build && npx next start -p ${WEB_PORT}`,
      url: web,
      timeout: 240_000,
      env: { NEXT_PUBLIC_API_URL: `http://localhost:${API_PORT}`, NEXT_TELEMETRY_DISABLED: '1' },
    },
  ],
})
