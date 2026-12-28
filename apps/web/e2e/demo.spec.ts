import { expect, test } from '@playwright/test'
import { failOnPageError } from './helpers'

test('try the demo as a buyer, then as a store with sales', async ({ page }) => {
  failOnPageError(page)
  await page.goto('/')
  await page.getByRole('button', { name: 'Try as buyer' }).click()
  await page.waitForURL('**/buyer')
  await page.getByRole('button', { name: 'See the store side' }).click()
  await page.waitForURL('**/merchant')
  await expect(page.getByRole('heading', { name: 'Chai Junction' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Revenue per day' })).toBeVisible()

  await page.goto('/merchant/orders')
  await page.getByRole('button', { name: 'Send', exact: true }).first().click()
  await page.getByRole('dialog').getByRole('button', { name: /sent/i }).click()
  await expect(page.getByRole('dialog')).toBeHidden()

  // The store's owner can shop as well, also in their own store.
  await page.goto('/buyer?intent=darjeeling%20tea')
  await expect(page.getByText('Darjeeling First Flush 100g').first()).toBeVisible()

  await page.goto('/')
  await page.getByRole('button', { name: 'Try as auditor' }).click()
  await page.waitForURL('**/audit')
  await page.getByText('Assam Breakfast Tea 250g').first().click()
  await expect(page.getByText(/checked against their seals. Nothing was changed/)).toBeVisible()
})
