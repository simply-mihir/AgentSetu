import { expect, test } from '@playwright/test'
import { PASSWORD, emailedLink, failOnPageError, newPage, signIn, signUp } from './helpers'

test('confirm an email address', async ({ page }) => {
  failOnPageError(page)
  const email = await signUp(page)
  await page.goto('/settings')
  await expect(page.getByText('Not confirmed')).toBeVisible()
  await page.goto(await emailedLink(email, 'verify'))
  await expect(page.getByText('Your email address is confirmed.')).toBeVisible()
  await page.goto('/settings')
  await expect(page.getByText('Confirmed', { exact: true })).toBeVisible()
})

test('reset a forgotten password', async ({ page, browser }) => {
  failOnPageError(page)
  const email = await signUp(page)

  const other = await newPage(browser)
  await other.goto('/auth')
  await other.getByRole('link', { name: 'Forgot password?' }).click()
  await other.getByLabel('Email').fill(email)
  await other.getByRole('button', { name: 'Email me a link' }).click()
  await expect(other.getByText(/link is on its way/)).toBeVisible()
  await other.goto(await emailedLink(email, 'reset'))
  await other.getByLabel(/New password/).fill('BetterPass9')
  await other.waitForTimeout(1100) // sign-in times count in whole seconds
  await other.getByRole('button', { name: 'Change password' }).click()
  await expect(other.getByText(/All devices were signed out/)).toBeVisible()

  await page.goto('/buyer/orders')
  await page.waitForURL(/\/auth\?expired/) // the first browser really is signed out
  await signIn(page, email, 'BetterPass9')
})

test('pages that need an account ask for sign-in, then return', async ({ page, browser }) => {
  failOnPageError(page)
  const email = await signUp(page)
  const other = await newPage(browser)
  await other.goto('/buyer/orders')
  await other.waitForURL(/\/auth\?redirect=/)
  await other.getByLabel('Email').fill(email)
  await other.getByLabel('Password').fill(PASSWORD)
  await other.getByRole('button', { name: 'Sign in', exact: true }).click()
  await other.waitForURL('**/buyer/orders')
})
