import { expect, test } from '@playwright/test'
import { PASSWORD, choose, createStore, failOnPageError, fillAddress, newPage, signIn, signUp, hold } from './helpers'

test('close a store for good, but not while an order is unpaid', async ({ page, browser }) => {
  failOnPageError(page)
  const store = await createStore()
  const buyer = await newPage(browser)
  await signUp(buyer)
  await choose(buyer, `${store.word} Lamp`)
  await fillAddress(buyer)
  await expect(buyer.getByRole('link', { name: /^Pay ₹/ })).toBeVisible()

  await signIn(page, store.email)
  await page.goto('/merchant')
  await page.getByRole('button', { name: 'Close store' }).click()
  await expect(page.getByRole('dialog')).toContainText(`open orders: ${store.word} Lamp`)
  await page.getByRole('button', { name: 'OK' }).click()

  await buyer.getByRole('button', { name: /^Cancel/ }).first().click()
  await expect(buyer.getByRole('link', { name: /^Pay ₹/ })).toHaveCount(0)

  await page.getByRole('button', { name: 'Close store' }).click()
  await page.getByLabel('Your password').fill(PASSWORD)
  await hold(page.getByRole('button', { name: 'close for good' }))
  await expect(page.getByRole('heading', { name: 'Create your store' })).toBeVisible()
})
