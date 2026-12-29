import { expect, test } from '@playwright/test'
import { choose, createStore, failOnPageError, fillAddress, newPage, pay, signIn, signUp } from './helpers'

test('buy, send and receive an order', async ({ page, browser }) => {
  failOnPageError(page)
  const store = await createStore()
  await signUp(page)
  await choose(page, `${store.word} lamp`)
  await fillAddress(page)
  await pay(page)
  await expect(page.getByText('Not sent yet')).toBeVisible()

  const seller = await newPage(browser)
  await signIn(seller, store.email)
  await seller.goto('/merchant/orders')
  await seller.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(seller.getByText(/12 Lake Road/)).toBeVisible()
  await seller.getByLabel(/Delivery company/).fill('India Post')
  await seller.getByLabel(/Tracking number/).fill('EM123')
  await seller.getByRole('button', { name: 'Mark as sent' }).click()
  await expect(seller.getByText('On its way')).toBeVisible()

  await page.reload()
  await expect(page.getByText(/EM123/)).toBeVisible()
  await page.getByRole('button', { name: 'I received it' }).click()
  await expect(page.getByText('Delivered', { exact: true })).toBeVisible()
})

test('spending limits: approve a larger order, block one that is too large', async ({ page }) => {
  failOnPageError(page)
  const store = await createStore()
  await signUp(page)

  await choose(page, `${store.word} carpet`)
  const approve = page.getByRole('button', { name: /^Approve/ })
  await expect(approve).toBeVisible()
  await expect(page.getByRole('link', { name: /^Pay ₹/ })).toHaveCount(0) // not before the buyer approves
  await approve.click()
  await fillAddress(page)
  await expect(page.getByRole('link', { name: 'Pay ₹900' })).toBeVisible()

  await choose(page, `${store.word} sofa`)
  await expect(page.getByText('Not allowed by the rules', { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: /^Pay ₹/ })).toHaveCount(0)
})

test('refund part of an order', async ({ page, browser }) => {
  failOnPageError(page)
  const store = await createStore()
  await signUp(page)
  await choose(page, `${store.word} lamp`)
  await fillAddress(page)
  await pay(page)
  await page.getByRole('button', { name: 'Request a refund' }).click()
  await page.getByLabel(/How much/).fill('120')
  await page.getByLabel(/What went wrong/).fill('The shade was cracked')
  await page.getByRole('button', { name: 'Request ₹120' }).click()
  await expect(page.getByText('Refund requested: ₹120')).toBeVisible()

  const seller = await newPage(browser)
  await signIn(seller, store.email)
  await seller.goto('/merchant/orders')
  await seller.getByRole('button', { name: 'Refund', exact: true }).click()
  await seller.getByRole('button', { name: 'Refund ₹120' }).click()
  await expect(seller.getByText('Partly refunded')).toBeVisible()

  await page.reload()
  await expect(page.getByText('Partly refunded: ₹120')).toBeVisible()
})

test('editing a product does not undo a sale made in the meantime', async ({ page, browser }) => {
  failOnPageError(page)
  const store = await createStore()
  const seller = await newPage(browser)
  await signIn(seller, store.email)
  await seller.goto('/merchant/products')
  await seller.getByRole('button', { name: `Edit ${store.word} Lamp` }).click()

  await signUp(page)
  await choose(page, `${store.word} lamp`)
  await fillAddress(page)
  await pay(page)

  await seller.getByLabel('Price (₹)').fill('310')
  await seller.getByRole('button', { name: 'Save product' }).click()
  const lamp = seller.getByRole('listitem').filter({ hasText: `${store.word} Lamp` })
  await expect(lamp).toContainText('₹310')
  await expect(lamp).toContainText('19 in stock')
})
