import { expect, test } from '@playwright/test'
import { MOVING, failOnPageError, signUp } from './helpers'

test.use(MOVING)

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

for (const graphics of [true, false]) {
  test(`every page has its own scene, ${graphics ? 'with' : 'without'} 3D graphics`, async ({ page }) => {
    failOnPageError(page)
    if (!graphics) await page.addInitScript(() => { HTMLCanvasElement.prototype.getContext = () => null })
    await signUp(page)
    const world = page.locator('.world')
    await expect(world).toHaveAttribute('data-place', 'shop')
    for (const [path, place] of [['/buyer/saved', 'saved'], ['/buyer/orders', 'orders'], ['/settings', 'settings']]) {
      await page.goto(path)
      await expect(world).toHaveAttribute('data-place', place)
      await expect(world.locator(graphics ? 'canvas, .world-picture' : '.world-picture')).toBeAttached()
    }
    // The world stays while the page changes, and gives way to the landing page's own scene.
    await page.getByRole('link', { name: 'Audit' }).click()
    await expect(world).toHaveAttribute('data-place', 'audit')
    await page.getByRole('link', { name: 'AgentSetu' }).first().click()
    await expect(world).toBeHidden()
  })
}
