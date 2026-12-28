import { expect, test } from '@playwright/test'
import { choose, createStore, failOnPageError, fillAddress, newPage, pay, signIn, signUp } from './helpers'

test('a store registers for GST, and a paid order has an invoice', async ({ page, browser }) => {
  failOnPageError(page)
  const store = await createStore()
  await signIn(page, store.email)
  await page.goto('/merchant/tax')
  await page.getByLabel('GSTIN').fill('27AAPFU0939F1ZX')
  await page.getByLabel('Registered address').fill('1 Hill Road, Mumbai 400050')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('alert').filter({ hasText: 'not a valid GSTIN' })).toBeVisible()
  await page.getByLabel('GSTIN').fill('27aapfu0939f1zv')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('GST details saved.')).toBeVisible()

  const buyer = await newPage(browser)
  await signUp(buyer)
  await choose(buyer, `${store.word} Lamp`)
  await fillAddress(buyer)
  await pay(buyer)
  await buyer.getByRole('link', { name: 'GST invoice' }).click()
  const invoice = buyer.getByRole('article', { name: 'Tax invoice' })
  await expect(invoice.getByText('Place of supply: Karnataka (29)')).toBeVisible()
  await expect(invoice.getByText(/^INV\/\d{4}\/00001$/)).toBeVisible()
  await expect(invoice.getByText('₹45.76').first()).toBeVisible() // 18% inside ₹300

  await page.goto('/merchant/orders')
  await page.getByRole('link', { name: 'Invoice' }).click()
  await expect(page.getByRole('article', { name: 'Tax invoice' })).toBeVisible()
})
