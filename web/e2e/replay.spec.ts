import { expect, test } from '@playwright/test'
import type { ReplayPage } from '@/modules/dashboard'

const marketTicks = (url: URL) => url.pathname === '/api/v1/market/ticks/'

test('a late guest catches up and resumes the live tape from the last cursor', async ({
  page,
}, testInfo) => {
  await page.setViewportSize({ width: 1200, height: 1100 })
  const firstPage = page.waitForResponse((res) => marketTicks(new URL(res.url())))
  await page.goto('/')
  const first = (await (await firstPage).json()) as ReplayPage
  expect(first.hasMore).toBe(true)
  expect(first.ticks[0].sequence).toBe(0)
  const status = page.getByRole('status')
  await expect(status).toHaveText('Live replay')
  const chart = page.getByRole('img', { name: /chart of released DMR prices/i })
  await expect(chart).toBeVisible()
  await expect(chart.locator('canvas').first()).toBeVisible()
  await expect(page.getByText('Latest received price')).toBeVisible()
  await expect(page.getByText(/Nov 27, 2026/)).toContainText(/5:00\s*PM New York time/i)
  await page.getByRole('button', { name: 'Last 5 minutes' }).click()
  await expect(page.getByText(/Every released tick from the last five minutes/)).toBeVisible()
  await expect(chart.locator('canvas').first()).toBeVisible()
  await page.getByRole('button', { name: 'Full session' }).click()
  await page.getByRole('button', { name: 'Fit chart to data' }).click()

  // Drop one request at the browser boundary; successful pages use the actual server and tape.
  let interruptedCursor: string | null = null
  await page.route(
    marketTicks,
    async (route) => {
      interruptedCursor = new URL(route.request().url()).searchParams.get('cursor')
      await route.abort('internetdisconnected')
    },
    { times: 1 }
  )
  await expect(status).toHaveText('Connection interrupted · retrying')
  await expect(chart).toBeVisible()
  expect(interruptedCursor).not.toBeNull()
  const recovery = await page.waitForResponse((res) => marketTicks(new URL(res.url())) && res.ok())
  const { ticks } = (await recovery.json()) as ReplayPage
  const lastSequence = Number(interruptedCursor!.split(':')[1])
  expect(new URL(recovery.url()).searchParams.get('cursor')).toBe(interruptedCursor)
  expect(ticks.map(({ sequence }) => sequence)).toEqual(
    Array.from({ length: ticks.length }, (_, index) => lastSequence + index + 1)
  )
  expect(ticks.length).toBeGreaterThan(0)
  await expect(status).toHaveText('Live replay')
  await page.screenshot({ path: testInfo.outputPath('dmr-replay.png'), fullPage: true })
})
