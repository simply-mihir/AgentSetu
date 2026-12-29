import { expect, test, type Page } from '@playwright/test'
import { MOVING, failOnPageError } from './helpers'

/** The server does not answer until the returned function is called. */
async function sleeping(page: Page) {
  failOnPageError(page)
  let asleep = true
  await page.route('**/health', route => asleep ? route.abort() : route.continue())
  return { wakeUp: () => { asleep = false }, isAsleep: () => asleep }
}
const screen = (page: Page) => page.getByRole('dialog', { name: 'Starting the server' })

test('the home page can be used while the server starts, and the demo opens by itself', async ({ page }) => {
  const server = await sleeping(page)
  const early: string[] = []
  page.on('request', request => { if (server.isAsleep() && request.url().includes('/v1/')) early.push(request.url()) })

  await page.goto('/')
  await expect(page.getByText('The demo server is starting.')).toBeVisible()
  await expect(screen(page)).toBeHidden() // nobody needs the server yet
  await page.getByRole('button', { name: 'Try as buyer' }).click()
  await expect(screen(page)).toBeVisible()
  await expect(page.getByRole('timer')).toHaveText(/^\d+ seconds$/)
  await page.keyboard.press('Escape')
  await expect(screen(page)).toBeVisible()
  expect(early).toEqual([])

  server.wakeUp()
  await page.waitForURL('**/buyer')
  await expect(page.locator('.wake-screen')).toBeHidden()
  await expect(page.getByPlaceholder(/./).first()).toBeEditable()
})

test('sign-in can be filled in while the server starts', async ({ page }) => {
  await sleeping(page)
  await page.goto('/auth')
  await expect(page.getByText('The demo server is starting.')).toBeVisible()
  await expect(screen(page)).toBeHidden()
  await page.getByLabel('Email').fill('someone@example.com')
})

test('after three minutes there is a message, and trying again works', async ({ page }) => {
  await page.clock.install()
  const server = await sleeping(page)
  await page.goto('/')
  await page.clock.runFor(3000)
  await page.getByRole('button', { name: 'Try as buyer' }).click()
  await expect(screen(page)).toBeVisible()
  await page.clock.fastForward('03:10')
  await expect(page.getByRole('heading', { name: 'The server is not answering' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Home page' })).toBeVisible()

  server.wakeUp()
  await page.getByRole('button', { name: 'Try again' }).click()
  await page.waitForURL('**/buyer')
})

test.describe('with motion', () => {
  test.use(MOVING)
  test('the agent crosses the bridge before the page appears', async ({ page }) => {
    const server = await sleeping(page)
    await page.goto('/')
    await page.getByRole('button', { name: 'Try as merchant' }).click()
    await expect(screen(page)).toBeVisible()
    server.wakeUp()
    await expect(page.getByRole('heading', { name: 'The server is ready' })).toBeVisible()
    await page.waitForURL('**/merchant')
    await expect(page.locator('.wake-screen')).toBeHidden()
    await expect(page.getByRole('heading', { name: 'Chai Junction' })).toBeVisible()
  })
})
