import { expect, test } from '@playwright/test'

// Records every Content-Security-Policy violation the page reports.
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as { cspViolations: string[] }
    w.cspViolations = []
    document.addEventListener('securitypolicyviolation', (e) => {
      w.cspViolations.push(`${e.violatedDirective} blocked ${e.blockedURI || '(inline)'}`)
    })
  })
})

const violations = (page: import('@playwright/test').Page) =>
  page.evaluate(() => (window as unknown as { cspViolations: string[] }).cspViolations)

test('the app is served with a restrictive Content-Security-Policy and security headers', async ({ page }) => {
  const response = await page.goto('/')
  const headers = response!.headers()
  expect(headers['content-security-policy']).toContain("script-src 'self'")
  expect(headers['content-security-policy']).toContain("frame-ancestors 'none'")
  expect(headers['x-content-type-options']).toBe('nosniff')
  expect(headers['x-frame-options']).toBe('DENY')
})

test('no page needs anything the policy blocks', async ({ page }) => {
  // search with results and an explanation
  await page.goto('/?q=phase+3+pembrolizumab+melanoma')
  await page.locator('ol > li').first().getByText('Why this result').click()
  await expect(page.getByText(/fused score/).first()).toBeVisible()
  // trial detail
  await page.locator('ol > li h3 a').first().click()
  await expect(page.getByRole('heading', { name: 'Linked entities' })).toBeVisible()
  // graph (canvas rendering)
  await page.getByRole('link', { name: 'Open in graph explorer' }).click()
  await expect(page.getByRole('heading', { name: 'Nodes' })).toBeVisible()
  // analytics (charts)
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name: 'Analytics' }).click()
  await expect(page.getByRole('heading', { name: 'Sources' })).toBeVisible({ timeout: 20_000 })
  expect(await violations(page)).toEqual([])
})
