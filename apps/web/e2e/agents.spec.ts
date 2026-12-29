import { expect, test } from '@playwright/test'
import { PASSWORD, createStore, failOnPageError, signUp, callAgentTool, hold } from './helpers'

test('give an agent a key, approve its order, then take the key away', async ({ page }) => {
  failOnPageError(page)
  const store = await createStore()
  await signUp(page)
  await page.goto('/settings')
  await page.getByRole('button', { name: 'Add an agent' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Name').fill('Home helper')
  await dialog.getByLabel('Most per order').fill('1000')
  await dialog.getByLabel('Most per day').fill('1000')
  await dialog.getByLabel('Your password').fill('Wrong123!')
  await dialog.getByRole('button', { name: 'Create key' }).click()
  await expect(dialog.getByRole('alert')).toHaveText(/password is not correct/)
  await dialog.getByLabel('Your password').fill(PASSWORD)
  await dialog.getByRole('button', { name: 'Create key' }).click()
  const key = await dialog.getByLabel('Agent key').inputValue()
  await dialog.getByRole('button', { name: 'Close' }).click()
  await expect(page.getByText('not used yet')).toBeVisible()

  const order = await callAgentTool(key, 'process_purchase_intent', { message: `${store.word} Carpet` })
  const transaction_id = order.transaction_id
  const { merchant_id, product_id } = order.candidates[0]
  await callAgentTool(key, 'select_product', { transaction_id, merchant_id, product_id })
  expect(await callAgentTool(key, 'approve_transaction', { transaction_id })).toMatchObject({ code: 'BUYER_APPROVAL_REQUIRED' })

  await page.goto('/buyer/orders')
  await expect(page.getByText('Started by Home helper')).toBeVisible()
  await page.getByRole('link', { name: 'Continue' }).click()
  await page.getByRole('button', { name: /^Approve/ }).click()
  await expect(page.getByLabel('Full name', { exact: true })).toBeVisible()

  await callAgentTool(key, 'set_delivery_address', {
    transaction_id, recipient_name: 'Asha Rao', phone: '9876543210', line1: '12 Lake Road', city: 'Bengaluru', state: 'Karnataka', postal_code: '560001',
  })
  expect((await callAgentTool(key, 'create_payment_link', { transaction_id })).payment_link_url).toBeTruthy()

  await page.goto('/settings')
  await page.getByRole('button', { name: 'Remove Home helper' }).click()
  await hold(page.getByRole('button', { name: 'Hold to remove agent' }))
  await expect(page.getByText('Key ends in')).toHaveCount(0)
  expect(await callAgentTool(key, 'list_transactions', {})).toMatchObject({ code: 'AUTH_REQUIRED' })
})
