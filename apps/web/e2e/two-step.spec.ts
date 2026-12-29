import { expect, test } from '@playwright/test'
import { PASSWORD, authenticatorCode, failOnPageError, signUp } from './helpers'

test('sign in with a code from an app, and with a recovery code', async ({ page }) => {
  failOnPageError(page)
  const email = await signUp(page)
  await page.goto('/settings')
  await page.getByRole('button', { name: 'Turn on' }).click()
  await page.getByLabel('Your password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByRole('img', { name: 'QR code' })).toBeVisible()
  const secret = await page.getByLabel('Setup key').inputValue()
  await page.getByLabel('Code from your app').fill('000000')
  await page.getByRole('dialog').getByRole('button', { name: 'Turn on' }).click()
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText('not correct')
  await page.getByLabel('Code from your app').fill(authenticatorCode(secret))
  await page.getByRole('dialog').getByRole('button', { name: 'Turn on' }).click()
  const recovery = await page.getByRole('list', { name: 'Recovery codes' }).getByRole('listitem').first().innerText()
  await page.getByRole('button', { name: 'I saved them' }).click()
  await expect(page.getByText('10 recovery codes left')).toBeVisible()

  const signInAgain = async (code: string) => {
    await page.getByRole('button', { name: 'Your account' }).click()
    await page.getByRole('menuitem', { name: 'Sign out' }).click()
    await page.waitForURL(url => !url.pathname.startsWith('/settings'))
    await page.goto('/auth?redirect=/settings')
    await page.getByLabel('Email').fill(email)
    await page.getByLabel('Password').fill(PASSWORD)
    await page.getByRole('button', { name: 'Sign in', exact: true }).click()
    await page.getByLabel('Code from your app').fill(code)
    await page.getByRole('button', { name: 'Sign in', exact: true }).click()
    await page.waitForURL('**/settings')
  }
  await signInAgain(authenticatorCode(secret, 1)) // the code of the setup was used, the next one is accepted early
  await signInAgain(recovery)
  await expect(page.getByText('9 recovery codes left')).toBeVisible()
})
