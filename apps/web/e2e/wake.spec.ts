import { expect, test } from '@playwright/test'
import { failOnPageError } from './helpers'

test('wait for a sleeping server instead of failing', async ({ page }) => {
  failOnPageError(page)
  let asleep = true
  const early: string[] = []
  await page.route('**/health', route => asleep ? route.abort() : route.continue())
  page.on('request', request => { if (asleep && request.url().includes('/v1/')) early.push(request.url()) })

  await page.goto('/')
  await page.getByRole('button', { name: 'Try as buyer' }).click()
  await expect(page.getByText('The demo server was asleep')).toBeVisible()
  expect(early).toEqual([])

  asleep = false
  await page.waitForURL('**/buyer')
  await expect(page.getByText('The demo server was asleep')).toBeHidden()
})
