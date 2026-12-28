import { expect, test } from '@playwright/test'
import { createStore, failOnPageError, fillAddress, pay, signUp } from './helpers'

test('order two products of one store together', async ({ page }) => {
  failOnPageError(page)
  const { word } = await createStore()
  await signUp(page)
  await page.goto('/buyer')
  const box = page.getByRole('textbox', { name: 'What would you like to buy?' })
  await box.fill(word)
  await box.press('Enter')
  await page.getByRole('button', { name: `Add ${word} Lamp to basket` }).click()
  await page.getByRole('button', { name: `Add ${word} Carpet to basket` }).click()
  await page.getByRole('link', { name: 'Basket, 2 products' }).click()

  await page.getByRole('group', { name: `Quantity of ${word} Lamp` }).getByRole('button', { name: 'More' }).click()
  await expect(page.getByText('Total ₹1,500')).toBeVisible()
  await page.getByRole('button', { name: `Order from ${word} Home` }).click()
  await expect(page.getByText(`2 × ${word} Lamp`)).toBeVisible()
  await page.getByRole('button', { name: 'Approve ₹1,500' }).click()
  await fillAddress(page)
  await pay(page)
  await expect(page.getByText(`2 × ${word} Lamp`, { exact: true })).toBeVisible()
  await expect(page.getByText(`1 × ${word} Carpet`, { exact: true })).toBeVisible()

  await page.goto('/buyer/basket')
  await expect(page.getByText('Your basket is empty.')).toBeVisible()
})
