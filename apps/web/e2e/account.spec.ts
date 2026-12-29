import { expect, test } from '@playwright/test'
import { PASSWORD, choose, createStore, emailedLink, failOnPageError, fillAddress, newPage, signIn, signUp, hold } from './helpers'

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
  await other.waitForURL('**/auth/forgot') // the page before it has an Email field too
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

test('delete an account, but not while an order is unpaid', async ({ page }) => {
  failOnPageError(page)
  const store = await createStore()
  const email = await signUp(page)
  await choose(page, `${store.word} Lamp`)
  await fillAddress(page)
  await expect(page.getByRole('link', { name: /^Pay ₹/ })).toBeVisible()

  const remove = async (password: string) => {
    const dialog = page.getByRole('dialog')
    if (!await dialog.isVisible()) await page.getByRole('button', { name: 'Delete account' }).click()
    await dialog.getByLabel('Your password').fill(password)
    await hold(dialog.getByRole('button', { name: 'delete for good' }))
    return dialog
  }
  await page.goto('/settings')
  await expect((await remove('Wrong123!')).getByRole('alert')).toHaveText(/password is not correct/)
  await expect((await remove(PASSWORD)).getByRole('alert')).toHaveText(/still have an open order/)

  await page.goto('/buyer/orders')
  await page.getByRole('link', { name: 'Continue' }).click()
  await page.getByRole('button', { name: /^Cancel/ }).first().click()
  await expect(page.getByRole('link', { name: /^Pay ₹/ })).toHaveCount(0)
  await page.goto('/settings')
  await remove(PASSWORD)
  await page.waitForURL(url => url.pathname === '/')

  await page.goto('/auth')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByText('Invalid email or password.').first()).toBeVisible()
})
