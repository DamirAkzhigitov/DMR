import { expect, test } from '@playwright/test'

test('guests can browse published New York dates and open public profiles', async ({
  page,
}, testInfo) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'Daily leaderboard' }).click()
  await expect(page.getByRole('heading', { name: '2026-11-25' })).toBeVisible()
  const table = page.getByRole('table', { name: 'Final standings' })
  await expect(table.locator('tbody tr td:first-child')).toHaveText(['1', '1', '3'])
  await expect(table.locator('tbody tr th')).toHaveText(['Spruce', 'Topaz', 'Coral'])
  await expect(table.getByRole('columnheader', { name: 'Player fills' })).toBeVisible()
  await expect(table.getByRole('columnheader', { name: 'Automatic fills' })).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('dmr-daily-leaderboard.png'), fullPage: true })

  await page.getByRole('link', { name: 'Previous session' }).click()
  await expect(page).toHaveURL(/\?date=2026-11-23$/)
  await expect(page.getByRole('heading', { name: '2026-11-23' })).toBeVisible()
  await page.getByRole('link', { name: 'Next session' }).click()
  await expect(page.getByRole('heading', { name: '2026-11-25' })).toBeVisible()
  await page.getByLabel('New York session date').fill('2026-11-24')
  await page.getByRole('button', { name: 'View results' }).click()
  await expect(page).toHaveURL(/\?date=2026-11-24$/)
  await expect(page.getByRole('alert')).toHaveText(
    'No finalized results are available for this date.'
  )
  await expect(table).toHaveCount(0)
  await page.getByRole('link', { name: 'Latest results' }).click()
  await table.getByRole('link', { name: 'Coral' }).click()

  await expect(page).toHaveURL(/\/players\/Coral$/)
  await expect(page.getByRole('heading', { name: 'Coral' })).toBeVisible()
  for (const [label, value] of [
    ['Days played', '2'],
    ['Winning days', '1'],
    ['Losing days', '1'],
    ['Flat days', '0'],
    ['Player trades', '2'],
    ['Gross gains', '8.00000 credits'],
    ['Gross losses', '1.25000 credits'],
    ['Net P&L', '6.75000 credits'],
  ]) {
    await expect(
      page
        .locator('dl div')
        .filter({ has: page.getByText(label, { exact: true }) })
        .locator('dd')
    ).toHaveText(value)
  }
  await expect(page.getByRole('link', { name: 'Sign in' })).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({ path: testInfo.outputPath('dmr-player-profile.png'), fullPage: true })
})
