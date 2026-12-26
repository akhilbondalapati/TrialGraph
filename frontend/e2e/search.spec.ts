import { expect, test } from '@playwright/test'

test.describe('search workspace', () => {
  test('home page shows the examples, the API status and the disclaimer', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'Search clinical trials' })).toBeVisible()
    await expect(page.getByRole('status').filter({ hasText: 'API ready' })).toBeVisible()
    await expect(page.getByText('Not medical advice.')).toBeVisible()
  })

  test('a query returns explained results and recognizes the drug it names', async ({ page }) => {
    await page.goto('/')
    await page.getByLabel('Search clinical trials').fill('pembrolizumab lung cancer')
    await page.getByRole('button', { name: 'Search', exact: true }).click()

    await expect(page).toHaveURL(/q=pembrolizumab\+lung\+cancer/)
    const results = page.locator('ol > li')
    await expect(results.first()).toBeVisible()
    expect(await results.count()).toBeGreaterThan(0)
    await expect(page.getByText(/\d[\d,]* trials?/).first()).toBeVisible()
    await expect(page.getByText('Recognized:')).toBeVisible()
    await expect(page.getByRole('link', { name: /pembrolizumab/i }).first()).toBeVisible()

    // the explanation is collapsed until asked for
    const first = results.first()
    await first.getByText('Why this result').click()
    await expect(first.getByText(/fused score/)).toBeVisible()
    await expect(first.getByRole('link', { name: /ClinicalTrials\.gov record/ })).toHaveAttribute(
      'href',
      /clinicaltrials\.gov\/study\/NCT\d{8}/,
    )
  })

  test('an example query runs from the welcome panel', async ({ page }) => {
    await page.goto('/')
    await page.getByRole('button', { name: 'PARP inhibitor ovarian cancer' }).click()
    await expect(page).toHaveURL(/q=PARP\+inhibitor\+ovarian\+cancer/)
    await expect(page.locator('ol > li').first()).toBeVisible()
  })

  test('phase and status in the query become visible, locked filters', async ({ page }) => {
    await page.goto('/?q=phase+3+Alzheimer+disease+recruiting')
    await expect(page.getByText('Filters read from your query:')).toBeVisible()
    const phase3 = page.getByRole('checkbox', { name: /Phase 3/ })
    await expect(phase3).toBeChecked()
    await expect(phase3).toBeDisabled()

    // searching the words literally removes the extracted filters
    await page.getByRole('button', { name: 'search the words literally' }).click()
    await expect(page).toHaveURL(/parse=0/)
    await expect(page.getByText('Query words are searched literally.')).toBeVisible()
    await expect(page.getByRole('checkbox', { name: /Phase 3/ })).toBeEnabled()
  })

  test('sidebar filters and retrieval mode are kept in the URL', async ({ page }) => {
    await page.goto('/?q=semaglutide')
    await expect(page.locator('ol > li').first()).toBeVisible()

    // filters live in the URL, so the box is checked once the navigation lands (not on click)
    const phase2 = page.getByRole('checkbox', { name: /Phase 2/ })
    await phase2.click()
    await expect(page).toHaveURL(/phase=PHASE2/)
    await expect(phase2).toBeChecked()
    await expect(page.getByRole('button', { name: /^Clear 1$/ })).toBeVisible()

    await page.getByRole('radio', { name: 'Keyword' }).click()
    await expect(page).toHaveURL(/mode=lexical/)
    await expect(page.getByRole('radio', { name: 'Keyword' })).toHaveAttribute('aria-checked', 'true')

    // the browser history restores the previous state
    await page.goBack()
    await expect(page).not.toHaveURL(/mode=lexical/)
    await expect(page.getByRole('radio', { name: 'Hybrid' })).toHaveAttribute('aria-checked', 'true')

    await page.getByRole('button', { name: /^Clear 1$/ }).click()
    await expect(page).not.toHaveURL(/phase=/)
  })

  test('text filters can be added and removed', async ({ page }) => {
    await page.goto('/?q=breast+cancer')
    await page.getByLabel('Sponsor').fill('National Cancer Institute')
    await page.getByLabel('Sponsor').press('Enter')
    await expect(page).toHaveURL(/sponsor=National/)
    await page.getByRole('button', { name: 'Remove sponsor filter National Cancer Institute' }).click()
    await expect(page).not.toHaveURL(/sponsor=/)
  })

  test('unknown routes show a not-found page with a way back', async ({ page }) => {
    await page.goto('/no-such-page')
    await expect(page.getByRole('heading', { name: 'Page not found' })).toBeVisible()
    await page.getByRole('link', { name: 'Back to search' }).click()
    await expect(page.getByRole('heading', { name: 'Search clinical trials' })).toBeVisible()
  })
})
