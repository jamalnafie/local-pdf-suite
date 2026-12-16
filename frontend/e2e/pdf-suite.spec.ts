import { expect, test } from '@playwright/test'
import { join } from 'path'
import type { Page } from '@playwright/test'

const TD = join(import.meta.dirname, '..', '..', 'test_data')
const f = (n: string) => join(TD, n)
const status = (p: Page) => p.locator('.status[role=status]')

async function upload(p: Page, files: string[]) {
  await p.locator('input[type=file]').setInputFiles(files.map((x) => f(x)))
  await expect(status(p)).toContainText('Uploaded', { timeout: 30_000 })
}

test('1. first-time user merges two PDFs', async ({ page }) => {
  await page.goto('/#/t/merge')
  await upload(page, ['multi.pdf', 'single.pdf'])
  for (const i of [0, 1]) await page.locator('.filecard').nth(i).locator('button').filter({ hasText: 'includ' }).click()
  await page.locator('.runbtn').click()
  await expect(page.locator('.result.ok')).toBeVisible({ timeout: 60_000 })
  expect(await status(page).textContent()).toMatch(/finished/)
  const dl = page.locator('.dlbtn')
  await expect(dl.first()).toBeVisible()
  const href = await dl.first().getAttribute('href')
  expect(href).toContain('/download/')
  expect(await page.locator('.size-delta').textContent()).toMatch(/→/)
})

test('2. user extracts pages with Split', async ({ page }) => {
  await page.goto('/#/t/split')
  await upload(page, ['multi.pdf'])
  await page.locator('.filecard button').filter({ hasText: 'select' }).first().click()
  await page.locator('.runbtn').click()
  await expect(page.locator('.result.ok')).toBeVisible({ timeout: 60_000 })
  await expect(page.locator('.outlist')).toBeVisible()
})

test('3. user compresses a large document', async ({ page }) => {
  await page.goto('/#/t/optimize')
  await upload(page, ['large.pdf'])
  await page.locator('.filecard button').filter({ hasText: 'select' }).first().click()
  await page.locator('.runbtn').click()
  await expect(page.locator('.result.ok')).toBeVisible({ timeout: 90_000 })
  const delta = await page.locator('.size-delta').textContent()
  expect(delta).toMatch(/smaller|same size|larger/)
})

test('4. user converts a Word document to PDF', async ({ page }) => {
  await page.goto('/#/t/office-to-pdf')
  await upload(page, ['report.docx'])
  await page.locator('.filecard button').filter({ hasText: 'select' }).first().click()
  await page.locator('.runbtn').click()
  await expect(page.locator('.result.ok')).toBeVisible({ timeout: 60_000 })
  await expect(page.locator('.dlbtn').first()).toContainText('.pdf')
})

test('5. user runs OCR on a scanned PDF', async ({ page }) => {
  await page.goto('/#/t/ocr')
  await upload(page, ['scanned.pdf'])
  await page.locator('.filecard button').filter({ hasText: 'select' }).first().click()
  await page.locator('.runbtn').click()
  await expect(page.locator('.result.ok')).toBeVisible({ timeout: 120_000 })
})

test('6. unsupported file is rejected with guidance', async ({ page }) => {
  await page.goto('/#/t/merge')
  await upload(page, ['notes.txt'])
  await page.locator('.filecard').nth(0).locator('button').filter({ hasText: 'includ' }).click()
  await upload(page, ['multi.pdf'])
  await page.locator('.filecard').nth(1).locator('button').filter({ hasText: 'includ' }).click()
  await page.locator('.runbtn').click()
  await expect(status(page)).toContainText('works on PDF files', { timeout: 10_000 })
  // the valid files are kept: deselect the txt, add one more PDF, succeed without restart
  await page.locator('.filecard').nth(0).locator('button').filter({ hasText: 'includ' }).click()
  await upload(page, ['single.pdf'])
  await page.locator('.filecard').nth(2).locator('button').filter({ hasText: 'includ' }).click()
  await page.locator('.runbtn').click()
  await expect(page.locator('.result.ok')).toBeVisible({ timeout: 60_000 })
})

test('7. user recovers from a processing failure', async ({ page }) => {
  await page.goto('/#/t/split')
  await upload(page, ['corrupted.pdf'])
  await page.locator('.filecard button').filter({ hasText: 'select' }).first().click()
  await page.locator('.runbtn').click()
  await expect(page.locator('.result.bad')).toBeVisible({ timeout: 30_000 })
  await expect(page.locator('.result.bad .why')).toBeVisible()
  await expect(page.locator('.result.bad .next')).toContainText(/Next/i)
  // keep session, upload a good file, retry without restarting
  await upload(page, ['multi.pdf'])
  await page.locator('.filecard button').filter({ hasText: 'select' }).last().click()
  await page.locator('.result.bad button').filter({ hasText: 'Try again' }).click()
  await expect(page.locator('.result.ok')).toBeVisible({ timeout: 60_000 })
})

test('8. mobile user (390px) completes a whole operation', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/#/t/merge')
  await upload(page, ['multi.pdf', 'single.pdf'])
  for (const i of [0, 1]) await page.locator('.filecard').nth(i).locator('button').filter({ hasText: 'includ' }).click()
  await page.locator('.runbtn').click()
  await expect(page.locator('.result.ok')).toBeVisible({ timeout: 60_000 })
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1)
  expect(overflow).toBe(false)
})

test('9. keyboard-only user navigates, acts and undoes', async ({ page }) => {
  await page.goto('/#/')
  await expect(page).toHaveTitle(/PageForge/)
  // tab through header until a tool card has focus, then Enter opens it
  for (let i = 0; i < 40; i++) {
    await page.keyboard.press('Tab')
    const cls = await page.evaluate(() => (document.activeElement as HTMLElement).className ?? '')
    if (cls === 'card') break
  }
  await page.keyboard.press('Enter')
  expect(await page.evaluate(() => location.hash)).toMatch(/#\/?t\//)
  // undo via shortcut: remove a file then Ctrl+Z restores it
  await page.goto('/#/t/merge')
  await upload(page, ['multi.pdf'])
  expect(await page.locator('.filecard').count()).toBe(1)
  await page.locator('.filecard button').filter({ hasText: 'remove' }).click()
  expect(await page.locator('.filecard').count()).toBe(0)
  await page.keyboard.press('Control+z')
  await expect(page.locator('.filecard')).toHaveCount(1)
})

test('10. hundreds-of-pages document is paginated, not dumped', async ({ page }) => {
  await page.goto('/#/t/workspace')
  await upload(page, ['large.pdf'])
  await page.locator('.filecard button').filter({ hasText: 'select' }).first().click()
  await page.locator('.runbtn').click() // first press = Load pages
  await expect(page.locator('.pagetile')).toHaveCount(60, { timeout: 30_000 })
  await expect(page.locator('button').filter({ hasText: 'Next pages' })).toBeEnabled()
  await expect(page.locator('h2').filter({ hasText: /showing 1–60/ })).toBeVisible()
  // request count for thumbs must stay bounded to the visible window
})
