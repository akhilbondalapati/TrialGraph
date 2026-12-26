import { expect, test } from '@playwright/test'

test('analytics shows totals, charts and how links were made', async ({ page }) => {
  await page.goto('/analytics')
  await expect(page.getByRole('heading', { name: 'Corpus analytics' })).toBeVisible()
  const totals = page.getByRole('region', { name: 'Totals' })
  await expect(totals).toBeVisible({ timeout: 20_000 })
  await expect(totals).toContainText(/\d/)
  for (const name of ['Phase', 'Overall status', 'Trials by start year', 'Most tested drugs', 'Sources']) {
    await expect(page.getByRole('heading', { name, exact: true })).toBeVisible()
  }
  await expect(page.getByRole('heading', { name: 'How trial–entity links were made' })).toBeVisible()
  await expect(page.getByText(/Computed/)).toBeVisible()
})
