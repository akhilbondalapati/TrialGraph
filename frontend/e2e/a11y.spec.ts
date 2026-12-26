import AxeBuilder from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'

/** WCAG 2.1 A and AA rules, checked by axe-core on the rendered page. */
async function violations(page: Page) {
  const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  return result.violations.map((v) => ({
    rule: v.id,
    impact: v.impact,
    help: v.help,
    nodes: v.nodes.slice(0, 5).map((n) => {
      const d = n.any[0]?.data as { fgColor?: string; bgColor?: string; contrastRatio?: number } | undefined
      const colours = d?.fgColor ? ` [${d.fgColor} on ${d.bgColor}, ${d.contrastRatio}:1]` : ''
      return `${n.html.slice(0, 140)}${colours}`
    }),
    count: v.nodes.length,
  }))
}

const pages: { name: string; open: (page: Page) => Promise<void> }[] = [
  {
    name: 'search home',
    open: async (page) => {
      await page.goto('/')
      await expect(page.getByRole('status').filter({ hasText: 'API ready' })).toBeVisible()
    },
  },
  {
    name: 'search results with an explanation open',
    open: async (page) => {
      await page.goto('/?q=phase+3+pembrolizumab+melanoma')
      await page.locator('ol > li').first().getByText('Why this result').click()
      await expect(page.getByText(/fused score/).first()).toBeVisible()
    },
  },
  {
    name: 'trial detail',
    open: async (page) => {
      await page.goto('/?q=pembrolizumab')
      await page.locator('ol > li h3 a').first().click()
      await expect(page.getByRole('heading', { name: 'Linked entities' })).toBeVisible()
    },
  },
  {
    name: 'graph explorer, start',
    open: async (page) => {
      await page.goto('/graph')
      await expect(page.getByRole('heading', { name: 'Pick a starting point' })).toBeVisible()
    },
  },
  {
    name: 'graph explorer, neighbourhood',
    open: async (page) => {
      await page.goto('/graph')
      await page.getByRole('button', { name: /PEMBROLIZUMAB/ }).click()
      await expect(page.getByRole('heading', { name: 'Nodes' })).toBeVisible()
    },
  },
  {
    name: 'graph explorer, connection',
    open: async (page) => {
      await page.goto('/graph')
      await page.getByRole('button', { name: /^Path:/ }).click()
      await expect(page.getByRole('heading', { name: 'Paths' })).toBeVisible({ timeout: 20_000 })
    },
  },
  {
    name: 'analytics',
    open: async (page) => {
      await page.goto('/analytics')
      await expect(page.getByRole('heading', { name: 'Sources' })).toBeVisible({ timeout: 20_000 })
    },
  },
  {
    name: 'not found',
    open: async (page) => {
      await page.goto('/nope')
      await expect(page.getByRole('heading', { name: 'Page not found' })).toBeVisible()
    },
  },
]

test.describe('accessibility (axe, WCAG 2.1 AA)', () => {
  for (const p of pages) {
    test(p.name, async ({ page }) => {
      await p.open(page)
      const found = await violations(page)
      if (found.length) console.log(`\n[${p.name}]\n${JSON.stringify(found, null, 1)}`)
      expect(found).toEqual([])
    })
  }
})
