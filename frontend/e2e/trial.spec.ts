import { expect, test } from '@playwright/test'

test.describe('trial detail', () => {
  test('a search result opens the trial with its record, entities and provenance', async ({ page }) => {
    await page.goto('/?q=pembrolizumab')
    const firstLink = page.locator('ol > li h3 a').first()
    const title = (await firstLink.textContent())?.trim() ?? ''
    expect(title.length).toBeGreaterThan(0)
    await firstLink.click()

    await expect(page).toHaveURL(/\/trials\/NCT\d{8}$/)
    const nct = page.url().split('/').pop()!
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(title)
    await expect(page.getByText(nct, { exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Key facts' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'View on ClinicalTrials.gov' })).toHaveAttribute(
      'href',
      `https://clinicaltrials.gov/study/${nct}`,
    )
    // pembrolizumab is linked to this trial, with the method and confidence of the link
    await expect(page.getByRole('heading', { name: 'Linked entities' })).toBeVisible()
    await expect(page.getByRole('link', { name: /PEMBROLIZUMAB/i }).first()).toBeVisible()

    await page.getByRole('link', { name: 'Open in graph explorer' }).click()
    await expect(page).toHaveURL(new RegExp(`/graph\\?node=trial%3A${nct}`))
    await expect(page.getByRole('img', { name: /graph/i })).toBeVisible()

    await page.goBack()
    await page.getByRole('button', { name: '← Back' }).click()
    await expect(page).toHaveURL(/\?q=pembrolizumab/)
  })

  test('an unknown NCT id shows an error instead of a blank page', async ({ page }) => {
    await page.goto('/trials/NCT99999999')
    await expect(page.getByRole('alert')).toContainText(/not found/i)
  })
})
