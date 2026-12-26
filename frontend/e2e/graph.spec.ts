import { expect, test } from '@playwright/test'

test.describe('graph explorer', () => {
  test('a drug picked by keyboard opens its neighbourhood with provenance', async ({ page }) => {
    await page.goto('/graph')
    await expect(page.getByRole('heading', { name: 'Pick a starting point' })).toBeVisible()

    const picker = page.getByRole('combobox', { name: 'Start from' })
    await picker.fill('pembrolizumab')
    await expect(page.getByRole('option').first()).toBeVisible()
    await picker.press('Enter')

    await expect(page).toHaveURL(/node=drug%3ACHEMBL/)
    const canvas = page.getByRole('img', { name: /graph/i })
    await expect(canvas).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Nodes' })).toBeVisible()
    await expect(page.getByRole('complementary', { name: 'Details' })).toContainText(/PEMBROLIZUMAB/i)
  })

  test('connection mode lists paths between two entities', async ({ page }) => {
    await page.goto('/graph')
    await page.getByRole('radio', { name: 'Connection' }).click()
    await expect(page).toHaveURL(/view=path/)

    // exact names: "From" is a substring of the neighbourhood view's "Start from", which is
    // still on screen until React commits the view switch
    const from = page.getByRole('combobox', { name: 'From', exact: true })
    const to = page.getByRole('combobox', { name: 'To', exact: true })
    await expect(to).toBeVisible()
    await from.fill('pembrolizumab')
    await page.getByRole('option').first().click()
    await to.fill('melanoma')
    await page.getByRole('option').first().click()

    await expect(page).toHaveURL(/from=drug/)
    await expect(page).toHaveURL(/to=disease/)
    await expect(page.getByRole('heading', { name: 'Paths' })).toBeVisible({ timeout: 20_000 })
  })
})
