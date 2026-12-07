import { expect, test } from '@playwright/test'

test('a guest can see DMR and navigate to account access on the same origin', async ({ page }) => {
  const response = page.waitForResponse((res) => res.url().endsWith('/api/v1/market/ticks/'))
  await page.goto('/')
  expect((await response).ok()).toBeTruthy()
  await expect(page.getByRole('heading', { name: 'One market. Same starting line.' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'DMR price replay' })).toBeVisible()
  await expect(page.getByRole('button', { name: /place order/i })).toHaveCount(0)
  await page.getByRole('link', { name: 'Request invite' }).click()
  await expect(page.getByRole('heading', { name: 'Request invite' })).toBeVisible()
  await expect(page.getByLabel('Email')).toBeVisible()
  await page.goto('/join')
  await expect(page.getByText('Open the link from your email to continue.')).toBeVisible()
})
