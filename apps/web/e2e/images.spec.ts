import { expect, test } from '@playwright/test'
import { createStore, failOnPageError, newPage, signIn, signUp } from './helpers'

test('a store uploads a picture that buyers see, and chooses its stock emails', async ({ page, browser }) => {
  failOnPageError(page)
  const store = await createStore()
  await signIn(page, store.email)
  await page.goto('/merchant/products')
  await page.getByRole('button', { name: `Edit ${store.word} Lamp` }).click()

  // A photo larger than the server takes, made here so that no file has to be kept.
  const photo = await page.evaluate(() => {
    const canvas = Object.assign(document.createElement('canvas'), { width: 3000, height: 1500 })
    const context = canvas.getContext('2d')!
    for (let x = 0; x < 3000; x += 20) for (let y = 0; y < 1500; y += 20) {
      context.fillStyle = `rgb(${(x * 7) % 256} ${(y * 13) % 256} ${(x * y) % 256})`
      context.fillRect(x, y, 20, 20)
    }
    return canvas.toDataURL('image/png').split(',')[1]
  })
  const file = page.getByLabel('Image link (optional): file')
  await file.setInputFiles({ name: 'notes.png', mimeType: 'image/png', buffer: Buffer.from('not a picture') })
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText('cannot open this file')
  await file.setInputFiles({ name: 'lamp.png', mimeType: 'image/png', buffer: Buffer.from(photo, 'base64') })
  await expect(page.getByLabel('Image link (optional)', { exact: true })).toHaveValue(/\/v1\/images\//)
  await page.getByRole('button', { name: 'Save product' }).click()
  const row = page.getByRole('listitem').filter({ hasText: `${store.word} Lamp` })
  await expect(row.locator('img')).toHaveJSProperty('naturalWidth', 1200)

  await page.getByLabel('Email me when a product').selectOption('has 10 or fewer left')
  await expect(page.getByText('Saved.')).toBeVisible()
  await page.reload()
  await expect(page.getByLabel('Email me when a product')).toHaveValue('10')

  const buyer = await newPage(browser)
  await signUp(buyer)
  const box = buyer.getByRole('textbox', { name: 'What would you like to buy?' })
  await box.fill(`${store.word} Lamp`)
  await box.press('Enter')
  await expect(buyer.locator('img[src*="/v1/images/"]').first()).toHaveJSProperty('naturalWidth', 1200)
})
