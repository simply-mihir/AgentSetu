import { createHmac, randomUUID } from 'node:crypto'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, type Browser, type Page, type Locator } from '@playwright/test'

export const API_PORT = 8101
export const WEB_PORT = 3101
/** Emails are saved here instead of being sent. */
export const MAIL_DIR = join(tmpdir(), 'agentsetu-e2e-mail')
/** Set by the first process and inherited by the test workers. */
const DATABASE = process.env.E2E_DATABASE ??= join(tmpdir(), `agentsetu-e2e-${process.pid}.db`)
/** Every service from services/api/.env is overridden, so nothing here can touch a real one. */
export const API_ENV = {
  APP_MODE: 'demo', ENVIRONMENT: 'test', TESTING: '1', SECRET_KEY: 'only-for-browser-tests-never-used-elsewhere',
  DATABASE_URL: `sqlite:///${DATABASE}`, REDIS_URL: '', SENTRY_DSN: '', ENCRYPTION_KEY: '',
  RAZORPAY_KEY_ID: '', RAZORPAY_KEY_SECRET: '', RAZORPAY_WEBHOOK_SECRET: '', PAYOUT_HOLD_DAYS: '0',
  OPENAI_API_KEY: 'sk-demo', OPENAI_BASE_URL: '',
  SMTP_HOST: '', EMAIL_FILE_DIR: MAIL_DIR,
  FRONTEND_URL: `http://localhost:${WEB_PORT}`, BASE_URL: `http://localhost:${API_PORT}`, CORS_ORIGINS: `http://localhost:${WEB_PORT}`,
}
const API = `http://localhost:${API_PORT}/v1`

/** For test.use: the scenes and animations move, as they do for most visitors. */
export const MOVING = { contextOptions: { reducedMotion: 'no-preference' as const } }

export const PASSWORD = 'TestPass123!'
export const newEmail = (who = 'buyer') => `${who}-${randomUUID()}@example.com`

async function call<T>(path: string, body: unknown, token = '', method = 'POST'): Promise<T> {
  const response = await fetch(API + path, {
    method, body: JSON.stringify(body),
    headers: { 'content-type': 'application/json', ...(token && { authorization: `Bearer ${token}` }) },
  })
  if (!response.ok) throw new Error(`${path}: ${response.status} ${await response.text()}`)
  return response.json()
}

/** A store of its own for each test, whose product names nothing else matches. */
export async function createStore() {
  const email = newEmail('owner')
  const word = 'Zeb' + [...randomUUID().replace(/\D/g, '')].slice(0, 8).map(digit => 'bcdfghjkln'[+digit]).join('')
  const { access_token } = await call<{ access_token: string }>('/auth/signup', { email, password: PASSWORD, role: 'MERCHANT_OWNER', display_name: 'Olu Owner' })
  const merchant_id = `store-${word.toLowerCase()}`
  const product = (product_id: string, name: string, price_inr: number) => ({
    product_id, name: `${word} ${name}`, category: 'home', price_inr, inventory_count: 20, delivery_sla_days: [1, 3], return_policy: '7_days',
  })
  await call('/merchants/import', {
    merchant_id, merchant_name: `${word} Home`,
    products: [product('lamp', 'Lamp', 300), product('rug', 'Carpet', 900), product('sofa', 'Sofa', 4000)],
  }, access_token)
  await call(`/merchants/${merchant_id}/policy`, {
    max_autonomous_spend_inr: 500, approval_threshold_inr: 1500, restricted_categories: [], refund_authority: 'merchant_review',
  }, access_token, 'PUT')
  return { email, word }
}

/** What an outside AI agent does: one MCP tool call. A refused call returns its error. */
export async function callAgentTool(key: string, name: string, args: object): Promise<any> {
  const answer = await call<{ result: { content: { text: string }[] } }>(
    '/mcp', { jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: args } }, key)
  return JSON.parse(answer.result.content[0].text)
}

/** Someone else's browser, with its own session. A page error fails the test. */
export async function newPage(browser: Browser) {
  const page = await (await browser.newContext()).newPage()
  failOnPageError(page)
  return page
}

export const failOnPageError = (page: Page) => page.on('pageerror', error => { throw error })

export async function signUp(page: Page, email = newEmail()) {
  await page.goto('/auth?mode=signup')
  await page.getByLabel('Display Name').fill('Asha Rao')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await page.waitForURL('**/buyer')
  return email
}

export async function signIn(page: Page, email: string, password = PASSWORD) {
  await page.goto('/auth')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await page.waitForURL(/\/(buyer|merchant)/)
}

/** Buttons for things that cannot be undone act after being held down. */
export const hold = (button: Locator) => button.click({ delay: 1200 })

/** Ask the agent for a product and choose it. */
export async function choose(page: Page, product: string) {
  await page.goto('/buyer')
  const box = page.getByRole('textbox', { name: 'What would you like to buy?' })
  await box.fill(product)
  await box.press('Enter')
  await page.getByRole('button', { name: /^(Select|Buy|Choose)/ }).first().click()
}

export async function fillAddress(page: Page) {
  for (const [label, value] of Object.entries({
    'Full name': 'Asha Rao', 'Mobile number': '98765 43210', 'House or flat, building, street': '12 Lake Road',
    'PIN code': '560001', City: 'Bengaluru', State: 'Karnataka',
  })) await page.getByLabel(label, { exact: true }).fill(value)
  await page.getByRole('button', { name: 'Save and continue' }).click()
}

/** Pay on the simulated payment page, which opens in a new tab, then open the receipt. */
export async function pay(page: Page) {
  const opened = page.waitForEvent('popup')
  await page.getByRole('link', { name: /^Pay ₹/ }).click()
  const tab = await opened
  await tab.getByRole('button', { name: /^Pay ₹/ }).click()
  await tab.waitForURL('**/payment/callback**')
  await page.getByRole('link', { name: /View receipt/ }).click()
  await expect(page.getByRole('heading', { name: 'Audit trail' })).toBeVisible()
  await expect(page.getByText(/checked against their seals. Nothing was changed/)).toBeVisible()
}

/** What an authenticator app shows for a setup key, now or some steps of 30 seconds later. */
export function authenticatorCode(secret: string, later = 0) {
  const bits = [...secret].map(letter => 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(letter).toString(2).padStart(5, '0')).join('')
  const step = Buffer.alloc(8)
  step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000) + later))
  const digest = createHmac('sha1', Buffer.from(bits.match(/.{8}/g)!.map(byte => parseInt(byte, 2)))).update(step).digest()
  return String((digest.readUInt32BE(digest[19] & 15) & 0x7fffffff) % 1_000_000).padStart(6, '0')
}

/** The newest link to `page` that was emailed to this address. */
export async function emailedLink(to: string, page: 'verify' | 'reset') {
  let link = ''
  await expect(() => {
    const found = existsSync(MAIL_DIR) ? readdirSync(MAIL_DIR).sort()
      .map(name => readFileSync(join(MAIL_DIR, name), 'utf8').replace(/=\r?\n/g, '').replace(/=3D/g, '='))
      .filter(mail => mail.includes(`To: ${to}`))
      .flatMap(mail => mail.match(new RegExp(`http\\S+/auth/${page}#token=[\\w-]+`)) || []) : []
    expect(found.length).toBeGreaterThan(0)
    link = found[found.length - 1]
  }).toPass({ timeout: 10_000 })
  return link
}
