import { Traffic, WORDS, outcome } from '../components/landing/traffic'
import { expect, test, type Page } from '@playwright/test'
import { MOVING, failOnPageError } from './helpers'

test.use(MOVING)

test('the landing page works without 3D graphics', async ({ page }) => {
  failOnPageError(page)
  await page.addInitScript(() => { HTMLCanvasElement.prototype.getContext = () => null })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/You stay in control/)
  await expect(page.locator('canvas')).toHaveCount(0)
  await expect(page.locator('.story-stage img')).toBeVisible()
  await page.getByRole('heading', { name: 'Every step leaves a seal.' }).scrollIntoViewIfNeeded()
  // The menu stays at the top.
  await expect(page.getByRole('link', { name: 'Sign In' })).toBeInViewport()
  await page.getByLabel('What would you like to buy?').fill('organic honey')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Select' }).first()).toBeVisible()
})

/** Scroll to a step of the story: 1 to 4. */
const showStep = (page: Page, step: number) => page.evaluate(step => {
  const story = document.querySelector<HTMLElement>('.story-stage')!.parentElement!
  window.scrollTo({ top: story.offsetTop + (story.offsetHeight - window.innerHeight) * step / 4, behavior: 'instant' })
}, step)

test('the example orders follow the limit', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await showStep(page, 2)
  const limit = page.getByLabel('Buy without asking, up to')
  const orders = page.getByRole('status', { name: 'Example orders' })
  for (const [value, answers] of [['0', ['₹120 waits', '₹1,240 waits']], ['500', ['₹349 paid', '₹898 waits']], ['1500', ['₹1,240 paid', '₹2,199 refused']]] as const) {
    await limit.fill(value)
    for (const answer of answers) await expect(orders).toContainText(answer)
  }
})

for (const graphics of [true, false]) {
  test(`an order at the gate waits until the visitor approves it, ${graphics ? 'with' : 'without'} 3D graphics`, async ({ page }) => {
    failOnPageError(page)
    if (!graphics) await page.addInitScript(() => { HTMLCanvasElement.prototype.getContext = () => null })
    await page.goto('/')
    await showStep(page, 3)
    await page.getByRole('button', { name: /^Approve ₹/ }).click({ timeout: 20_000 })
    await expect(page.getByText(/^You approved 1/)).toBeVisible()
  })
}

test('on a phone nothing is wider than the screen', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  for (const path of ['/', '/auth?mode=signup']) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
  }
})

for (const width of [1920, 390]) {
  test(`the whole name shows at the end of the page, ${width} wide`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 })
    await page.goto('/')
    const name = page.locator('footer p')
    // Fonts have empty space around the letters, so the letters themselves are measured.
    const room = () => name.evaluate(async element => {
      await document.fonts.ready
      window.scrollTo({ top: document.body.scrollHeight, behavior: 'instant' })
      const style = getComputedStyle(element)
      const pen = document.createElement('canvas').getContext('2d')!
      pen.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`
      const letters = pen.measureText(element.textContent!)
      const marker = element.appendChild(document.createElement('span'))
      marker.style.display = 'inline-block' // an empty one stands on the baseline
      const baseline = marker.getBoundingClientRect().bottom
      marker.remove()
      const box = element.parentElement!.getBoundingClientRect()
      return Math.min(baseline - letters.actualBoundingBoxAscent - box.top, Math.min(box.bottom, innerHeight) - baseline - letters.actualBoundingBoxDescent)
    })
    await expect.poll(room).toBeGreaterThan(0)
  })
}

test('an order on the bridge says "waits", and "paid" once it is approved', () => {
  const traffic = new Traffic()
  traffic.set({ manual: true })
  const waiting = () => traffic.orders.find(order => order.phase === 'hover')
  for (let i = 0; i < 600 && !waiting(); i++) traffic.step(0.1)
  const order = waiting()!
  expect(WORDS[outcome(order)!]).toBe('waits')
  traffic.approve(order)
  expect(WORDS[outcome(order)!]).toBe('paid')
  while (order.phase !== 'off') {
    expect(WORDS[outcome(order)!]).toBe('paid')
    traffic.step(0.1)
  }
})
