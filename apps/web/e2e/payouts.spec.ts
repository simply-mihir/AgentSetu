import { expect, test } from '@playwright/test'
import { choose, createStore, failOnPageError, fillAddress, newPage, pay, signIn, signUp } from './helpers'

test('a store adds its bank account and is paid for a sent order', async ({ page, browser }) => {
  failOnPageError(page)
  const store = await createStore()
  const buyer = await newPage(browser)
  await signUp(buyer)
  await choose(buyer, `${store.word} Lamp`)
  await fillAddress(buyer)
  await pay(buyer)

  await signIn(page, store.email)
  await page.goto('/merchant/orders')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: /sent/i }).click()
  await expect(page.getByRole('button', { name: 'Mark delivered' })).toBeVisible()
  await page.goto('/merchant/payouts')
  await page.getByRole('button', { name: 'Add bank account' }).click()
  await page.getByLabel('Account holder').fill('Olu Owner')
  await page.getByLabel('Account number', { exact: true }).fill('0000 1111 2222')
  await page.getByLabel('Account number again').fill('0000 1111 2223')
  await page.getByLabel('IFSC').fill('test0000001')
  await page.getByRole('button', { name: 'Save account' }).click()
  await expect(page.getByRole('alert').filter({ hasText: 'different' })).toBeVisible()
  await page.getByLabel('Account number again').fill('000011112222')
  await page.getByRole('button', { name: 'Save account' }).click()
  await expect(page.getByText('Olu Owner, TEST0000001, account ending 2222', { exact: true })).toBeVisible()

  // 2% of ₹300 stays with the platform. The rest is paid at once, because the money was ready.
  await expect(page.getByText('Paid', { exact: true })).toBeVisible()
  await expect(page.getByText('₹294', { exact: true })).toBeVisible()
  await expect(page.getByText(/SIM[0-9A-F]{10}/)).toBeVisible()
  await expect(page.getByText('AgentSetu keeps 2% of each order after refunds, ₹6 so far.', { exact: false })).toBeVisible()
})
