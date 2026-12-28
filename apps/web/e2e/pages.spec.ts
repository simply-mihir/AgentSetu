import { expect, test } from '@playwright/test'
import { failOnPageError, signUp } from './helpers'

test('every main page fits a phone screen', async ({ page }) => {
  failOnPageError(page)
  await page.setViewportSize({ width: 375, height: 812 })
  await signUp(page)
  for (const path of ['/', '/auth/forgot', '/buyer', '/buyer/orders', '/settings']) {
    await page.goto(path)
    await expect(page.locator('body')).toContainText('AgentSetu')
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    expect(overflow, `${path} scrolls sideways`).toBeLessThanOrEqual(0)
  }
})

test('the browser tab has an icon', async ({ page, request }) => {
  await page.goto('/')
  const icon = await page.locator('link[rel="icon"]').getAttribute('href')
  expect((await request.get(icon!)).headers()['content-type']).toContain('image/svg+xml')
})
