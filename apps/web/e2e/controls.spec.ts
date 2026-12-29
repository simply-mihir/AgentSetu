import { expect, test, type Page } from '@playwright/test'
import { MOVING, failOnPageError, hold } from './helpers'

test.use(MOVING)

const demo = async (page: Page, who: 'buyer' | 'merchant') => {
  failOnPageError(page)
  await page.goto('/')
  await page.getByRole('button', { name: `Try as ${who}` }).click()
  await page.waitForURL(`**/${who}`)
}
const width = async (page: Page, label: string) => (await page.getByLabel(label).locator('..').boundingBox())!.width

test('search opens, the menu grows from its button, and removing needs a hold', async ({ page }) => {
  await demo(page, 'merchant')
  await page.getByRole('link', { name: 'Products' }).click()
  const search = page.getByLabel('Search products')
  const rows = page.locator('.sheet > li')
  await expect(rows).toHaveCount(6)
  expect(await width(page, 'Search products')).toBeLessThan(50)
  await search.fill('strainer')
  await expect(rows).toHaveCount(1)
  await expect.poll(() => width(page, 'Search products')).toBeGreaterThan(200)

  const more = page.getByRole('button', { name: 'More for Steel Tea Strainer' })
  await more.click()
  await expect(page.getByRole('menuitem', { name: 'Add a size or colour' })).toBeFocused()
  const [button, menu] = [(await more.boundingBox())!, page.getByRole('menu')]
  const [originX] = (await menu.evaluate(el => getComputedStyle(el).transformOrigin)).split(' ').map(parseFloat)
  const left = await menu.evaluate(el => parseFloat(el.style.left))
  expect(Math.abs(left + originX - (button.x + button.width / 2))).toBeLessThan(2)
  await page.keyboard.press('Escape')
  await expect(menu).toBeHidden()
  await expect(more).toBeFocused()

  await page.keyboard.press('Enter')
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('Enter')
  const remove = page.getByRole('button', { name: 'Hold to remove' })
  await remove.click() // a short press does nothing
  await page.waitForTimeout(1100)
  await expect(remove).toBeVisible()
  await hold(remove)
  await expect(remove).toBeHidden()
  await search.press('Escape')
  await expect(rows).toHaveCount(5)
})

test('a switch pauses the store, a pill glides, and a button shows its progress', async ({ page }) => {
  await demo(page, 'merchant')
  await page.getByRole('switch', { name: 'Open to agents' }).click()
  await expect(page.getByText('Paused', { exact: true })).toBeVisible()
  await expect(page.getByRole('switch', { name: 'Open to agents' })).not.toBeChecked()
  await page.getByRole('button', { name: '7 days', exact: true }).click()
  await expect(page.getByRole('button', { name: '7 days', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByText(/in 7 days, before refunds/)).toBeVisible()

  await page.getByRole('link', { name: 'Agent policy' }).click()
  let answer = () => {}
  const held = new Promise<void>(resolve => { answer = resolve })
  await page.route('**/policy', async route => { if (route.request().method() !== 'GET') await held; await route.continue() })
  const save = page.locator('.progress-button')
  await save.click()
  await expect(save).toHaveAttribute('data-state', 'busy')
  answer()
  await expect(save).toHaveAttribute('data-state', 'done')
  await expect(save).toHaveAttribute('data-state', 'idle')
  await expect(page.getByRole('button', { name: 'Save policy' })).toBeEnabled()
})

test('buttons pull, objects fly up, and the heart fills', async ({ page }) => {
  failOnPageError(page)
  await page.goto('/')
  const pulled = page.getByRole('link', { name: 'Sign In' })
  const start = (await pulled.boundingBox())!
  await page.mouse.move(start.x + start.width - 4, start.y + start.height / 2)
  await expect.poll(async () => (await pulled.boundingBox())!.x - start.x).toBeGreaterThan(5)
  await page.mouse.move(5, 500)
  await expect.poll(async () => Math.abs((await pulled.boundingBox())!.x - start.x)).toBeLessThan(1)

  await demo(page, 'buyer')
  const ask = page.getByRole('button', { name: 'Groceries' }), object = ask.locator('span').first()
  const box = (await ask.boundingBox())!
  await page.mouse.move(box.x + 5, box.y + 20)
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 4 })
  await expect.poll(() => object.evaluate(el => new DOMMatrix(getComputedStyle(el).transform).m42)).toBeLessThan(-3)
  await ask.click()
  const heart = page.getByRole('button', { name: /^Save / }).first()
  await expect(heart).toHaveAttribute('aria-pressed', 'false')
  await heart.click()
  await expect(heart.locator('.liquid-heart')).toHaveAttribute('data-full', 'true')
})

test('a full hold counts, even if the page was too busy to notice it in time', async ({ page }) => {
  await demo(page, 'merchant')
  await page.getByRole('link', { name: 'Products' }).click()
  await page.getByRole('button', { name: 'More for Steel Tea Strainer' }).click()
  await page.getByRole('menuitem', { name: 'Remove' }).click()
  const remove = page.getByRole('button', { name: 'Hold to remove' })
  const pressFor = (ms: number) => remove.evaluate((button, ms) => {
    const send = (type: string) => button.dispatchEvent(new PointerEvent(type, { bubbles: true, button: 0 }))
    send('pointerdown')
    const end = performance.now() + ms
    while (performance.now() < end); // no timer can run now, so the release comes before it
    send('pointerup')
  }, ms)
  await pressFor(600)
  await page.waitForTimeout(500)
  await expect(remove).toBeEnabled() // too short
  await pressFor(1000)
  await expect(remove).toBeHidden()
})
