import { expect, test } from '@playwright/test'
import { failOnPageError } from './helpers'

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

test('the example order follows the limits', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  const amount = page.getByLabel('Order total')
  const answer = page.locator('#features').getByRole('status')
  for (const [value, title] of [['499', 'May be paid'], ['549', 'Waits for you'], ['1499', 'Waits for you'], ['1549', 'Refused']]) {
    await amount.fill(value)
    await expect(answer).toContainText(title)
  }
})

test('on a phone nothing is wider than the screen', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  for (const path of ['/', '/auth?mode=signup']) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
  }
})
