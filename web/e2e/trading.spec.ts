import { expect, type Page, test } from '@playwright/test'
import type { Session } from '@/shared/api/client'
import {
  FillReason,
  OrderKind,
  OrderStatus,
  type TradeOrder,
  type TradingSnapshot,
} from '@/modules/trading'

const trading = '/api/v1/trading/2026-11-27/'
const clock = 'http://127.0.0.1:8012/__playwright/clock/'

async function signIn(page: Page, handle: string) {
  await page.goto('/sign-in')
  await page.getByLabel('Email').fill(`${handle}@example.test`)
  await page.getByLabel('Password', { exact: true }).fill('fixture-only-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Place order' })).toBeEnabled()
}

test('verified players trade privately, recover a lost response, and settle to a fresh day', async ({
  page,
  browser,
  request,
}, testInfo) => {
  const otherContext = await browser.newContext({ baseURL: testInfo.project.use.baseURL })
  try {
    await signIn(page, 'playwright_trader')
    const ticket = page.getByRole('region', { name: 'Your trading account' })
    const submit = ticket.getByRole('button', { name: 'Place order' })
    const quantity = ticket.getByLabel('Quantity (shares)')
    await expect(ticket.getByText('10,000.00 credits')).toBeVisible()

    const other = await otherContext.newPage()
    await signIn(other, 'playwright_other')
    await ticket.getByLabel('Order type').selectOption(OrderKind.Limit)
    await quantity.fill('0.501')
    await ticket.getByLabel('Limit price (credits)').fill('1.00')
    const accepted = page.waitForResponse(
      (res) => res.url().endsWith(`${trading}orders/`) && res.status() === 201
    )
    await submit.click()
    const open = (await (await accepted).json()) as TradeOrder
    await expect(ticket.getByText('Limit order is open.')).toBeVisible()
    const otherSnapshot = (await (await other.request.get(trading)).json()) as TradingSnapshot
    expect(otherSnapshot.openOrders).toEqual([])
    expect(otherSnapshot.fills).toEqual([])
    const { csrfToken } = (await (
      await other.request.get('/api/v1/account/session/')
    ).json()) as Session
    expect(
      (
        await other.request.post(`${trading}orders/${open.id}/cancel/`, {
          headers: { 'X-CSRFToken': csrfToken },
        })
      ).status()
    ).toBe(404)
    await ticket.getByRole('button', { name: /cancel order/i }).click()
    await expect(ticket.getByText('Order canceled.')).toBeVisible()
    await expect(ticket.getByText('No open orders.')).toBeVisible()

    // Commit the order on the real server, then drop only the browser's response.
    await page.route(
      `**${trading}orders/`,
      async (route) => {
        const response = await route.fetch()
        expect(response.status()).toBe(201)
        await route.abort('internetdisconnected')
      },
      { times: 1 }
    )
    await ticket.getByLabel('Order type').selectOption(OrderKind.Market)
    await quantity.fill('1.001')
    await submit.click()
    const retry = ticket.getByRole('button', { name: 'Retry same order' })
    await expect(retry).toBeVisible()
    const replayed = page.waitForResponse(
      (res) => res.url().endsWith(`${trading}orders/`) && res.status() === 200
    )
    await retry.click()
    expect(((await (await replayed).json()) as TradeOrder).status).toBe(OrderStatus.Filled)
    await expect(ticket.getByText('Order filled.')).toBeVisible()
    await expect(ticket.getByText('Buy 1.001 DMR')).toHaveCount(1)
    await expect(other.getByText('No fills this session.')).toBeVisible()

    expect((await request.post(`${clock}close/`)).status()).toBe(204)
    await expect(ticket.getByText('Automatic session close', { exact: false })).toBeVisible()
    await expect(ticket.getByText('Final P&L')).toBeVisible()
    await expect(submit).toHaveCount(0)
    const closed = (await (await page.request.get(trading)).json()) as TradingSnapshot
    expect(closed.position).toBe('0.000')
    expect(closed.result).toMatchObject({ playerFills: 1, automaticFills: 1 })
    expect(closed.fills.map(({ reason, fee }) => [reason, fee])).toEqual([
      [FillReason.Close, '1.00000'],
      [FillReason.Player, '1.00000'],
    ])
    await ticket.screenshot({ path: testInfo.outputPath('dmr-trading-settled.png') })

    expect((await request.post(`${clock}next/`)).status()).toBe(204)
    await expect(ticket.getByText('10,000.00 credits')).toBeVisible()
    await expect(ticket.getByText('No open orders.')).toBeVisible()
    await expect(ticket.getByText('No fills this session.')).toBeVisible()
    await expect(submit).toBeEnabled()
  } finally {
    await otherContext.close()
    await request.post(`${clock}live/`)
  }
})
