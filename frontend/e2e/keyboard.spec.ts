import { expect, test } from '@playwright/test'

test.describe('keyboard and screen-reader support', () => {
  test('the first Tab reaches a skip link that jumps past the header', async ({ page }) => {
    await page.goto('/')
    await page.keyboard.press('Tab')
    const skip = page.getByRole('link', { name: 'Skip to main content' })
    await expect(skip).toBeFocused()
    await expect(skip).toBeVisible()
    await page.keyboard.press('Enter')
    await expect(page.locator('main')).toBeFocused()
    // the next Tab lands in the page, not in the navigation
    await page.keyboard.press('Tab')
    await expect(page.getByLabel('Search clinical trials')).toBeFocused()
  })

  test('each page has its own title, and focus moves to the content on page change', async ({ page }) => {
    await page.goto('/?q=pembrolizumab')
    await expect(page).toHaveTitle('pembrolizumab – Search · TrialGraph')
    await page.locator('ol > li h3 a').first().click()
    await expect(page).toHaveTitle(/^NCT\d{8}: .+ · TrialGraph$/)
    await expect(page.locator('main')).toBeFocused()

    const nav = page.getByRole('navigation', { name: 'Primary' })
    await nav.getByRole('link', { name: 'Analytics' }).click()
    await expect(page).toHaveTitle('Corpus analytics · TrialGraph')
    await nav.getByRole('link', { name: 'Graph', exact: true }).click()
    await expect(page).toHaveTitle('Knowledge graph · TrialGraph')
  })

  test('retrieval mode changes with the arrow keys', async ({ page }) => {
    await page.goto('/?q=semaglutide')
    const hybrid = page.getByRole('radio', { name: 'Hybrid' })
    await hybrid.focus()
    await page.keyboard.press('ArrowRight')
    await expect(page).toHaveURL(/mode=lexical/)
    await expect(page.getByRole('radio', { name: 'Keyword' })).toBeFocused()
  })

  test('the graph explorer works without a mouse: pick, select a node, expand it', async ({ page }) => {
    await page.goto('/graph')
    const picker = page.getByRole('combobox', { name: 'Start from' })
    await picker.focus()
    await page.keyboard.type('pembrolizumab')
    await expect(page.getByRole('option').first()).toBeVisible()
    await page.keyboard.press('ArrowDown')
    await page.keyboard.press('ArrowUp')
    await page.keyboard.press('Enter')
    await expect(page.getByRole('heading', { name: 'Nodes' })).toBeVisible()

    // the node list is the canvas's text alternative; its buttons select nodes
    const nodes = page.locator('div').filter({ has: page.getByRole('heading', { name: 'Nodes', exact: true }) }).last()
    const firstNode = nodes.getByRole('button').first()
    const label = (await firstNode.getAttribute('title')) ?? ''
    await firstNode.focus()
    await page.keyboard.press('Enter')
    const details = page.getByRole('complementary', { name: 'Details' })
    await expect(details).toContainText(label.slice(0, 20))

    // expanding the selected node is a button, so it works from the keyboard too
    const expand = details.getByRole('button', { name: 'Expand' })
    await expand.focus()
    await page.keyboard.press('Enter')
    await expect(page.getByText(/Expanded .+: \+\d+ nodes/)).toBeVisible({ timeout: 20_000 })
  })
})
