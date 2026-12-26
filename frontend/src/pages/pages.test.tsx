import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { DRUG, pathResponse, searchResponse, statistics, subgraph, trialDetail, trialEntities } from '../test/fixtures'
import { location, mockApi, renderApp } from '../test/utils'

// Cytoscape needs a real canvas; the page logic is tested through the text alternatives.
vi.mock('../components/GraphCanvas', () => ({
  GraphCanvas: ({ elements, highlight }: { elements: unknown[]; highlight?: { edges: Set<number> } }) => (
    <div data-testid="graph-canvas">
      {elements.length} elements; highlighted edges {[...(highlight?.edges ?? [])].join(',')}
    </div>
  ),
}))

afterEach(() => vi.unstubAllGlobals())

describe('search workspace', () => {
  it('shows results, the query interpretation and why each result matched', async () => {
    const calls = mockApi({ '/api/v1/search': () => searchResponse })
    renderApp('/?q=Keytruda+phase+3+lung+cancer')
    expect(await screen.findByRole('link', { name: 'Pembrolizumab in advanced lung cancer' })).toHaveAttribute('href', '/trials/NCT00000001')
    expect(screen.getByText('Keytruda → PEMBROLIZUMAB')).toBeInTheDocument()
    // a filter read from the query is shown checked and locked, not as a user filter
    const phase3 = screen.getByRole('checkbox', { name: /Phase 3/ })
    expect(phase3).toBeChecked()
    expect(phase3).toBeDisabled()
    expect(screen.getByText(/Counts are over the top 2 ranked trials/)).toBeInTheDocument()
    fireEvent.click(screen.getAllByText('Why this result')[0])
    expect(screen.getByText(/keyword rank 2 · semantic rank 2/)).toBeInTheDocument()
    expect(screen.getByText(/intervention linked to PEMBROLIZUMAB/)).toBeInTheDocument()
    const search = calls.find((u) => u.pathname === '/api/v1/search')!
    expect(search.searchParams.get('entities')).toBe('true')
  })

  it('keeps every control in the URL and sends it to the API', async () => {
    const calls = mockApi({ '/api/v1/search': () => searchResponse })
    renderApp('/?q=lung')
    await screen.findByText('Keytruda → PEMBROLIZUMAB')
    fireEvent.click(screen.getByRole('checkbox', { name: /Rank by linked entities/ }))
    fireEvent.click(screen.getByRole('checkbox', { name: /Terminated/ }))
    fireEvent.click(screen.getByRole('radio', { name: 'Keyword' }))
    await waitFor(() => expect(location()).toBe('/?q=lung&mode=lexical&entities=0&status=TERMINATED'))
    await waitFor(() => {
      const last = calls.filter((u) => u.pathname === '/api/v1/search').at(-1)!
      expect(last.searchParams.get('mode')).toBe('lexical')
      expect(last.searchParams.get('entities')).toBe('false')
      expect(last.searchParams.getAll('status')).toEqual(['TERMINATED'])
    })
  })

  it('reports API errors instead of an empty list', async () => {
    mockApi({})
    renderApp('/?q=lung')
    expect(await screen.findByRole('alert')).toHaveTextContent('no fixture for /api/v1/search')
  })
})

describe('trial detail', () => {
  it('shows registry facts and how each linked entity was resolved', async () => {
    mockApi({
      '/api/v1/trials/NCT00000001': () => trialDetail,
      '/api/v1/trials/NCT00000001/entities': () => trialEntities,
    })
    renderApp('/trials/nct00000001')
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('Pembrolizumab in advanced lung cancer')
    expect(screen.getByText('Partner Org')).toBeInTheDocument()
    const row = (await screen.findByText('name_unique')).closest('tr')!
    expect(within(row).getByText('PEMBROLIZUMAB')).toBeInTheDocument()
    expect(within(row).getByText('0.80')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Open in graph explorer/ })).toHaveAttribute('href', '/graph?node=trial%3ANCT00000001')
    expect(screen.getByText('Showing 1 of 3 sites.')).toBeInTheDocument()
  })
})

describe('graph explorer', () => {
  it('reports truncation and exposes nodes and edge provenance as text', async () => {
    mockApi({ '/api/v1/graph/subgraph': () => subgraph, '/api/v1/graph/neighbors': () => ({ node: subgraph.nodes[0], total: 0, offset: 0, limit: 1, groups: [], neighbours: [] }) })
    renderApp(`/graph?node=${DRUG}&inferred=1`)
    expect(await screen.findByText(/Node limit \(150\) reached/)).toBeInTheDocument()
    expect(screen.getByText(/1 node has more than 25 neighbours/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'DRUGAMAB' }))
    fireEvent.click(await screen.findByRole('button', { name: /DRUGAMAB investigated for disease one/ }))
    expect(screen.getByText(/Inferred by TrialGraph, not stated by any source/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'NCT00000001' })).toHaveAttribute('href', '/trials/NCT00000001')
    fireEvent.click(screen.getByRole('button', { name: 'DRUGAMAB' }))
    fireEvent.click(screen.getByRole('button', { name: /DRUGAMAB targets GENE1/ }))
    const details = screen.getByRole('complementary', { name: 'Details' })
    expect(within(details).getByText('direct')).toBeInTheDocument()
    expect(within(details).getByText('DRUGAMAB targets GENE1')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /111/ })).toHaveAttribute('href', 'https://europepmc.org/abstract/MED/111')
  })

  it('finds connections and highlights the chosen path', async () => {
    const calls = mockApi({ '/api/v1/graph/path': () => pathResponse, '/api/v1/graph/neighbors': () => ({ node: subgraph.nodes[0], total: 0, offset: 0, limit: 1, groups: [], neighbours: [] }) })
    renderApp(`/graph?view=path&from=${DRUG}&to=disease:EFO_1`)
    expect(await screen.findByText(/shortest path of/)).toBeInTheDocument()
    expect(screen.getByText(/Exhaustive search · 12 edges explored/)).toBeInTheDocument()
    expect(screen.getByTestId('graph-canvas')).toHaveTextContent('highlighted edges 3,4')
    expect(calls.find((u) => u.pathname === '/api/v1/graph/path')!.searchParams.get('include_inferred')).toBe('false')
  })
})

describe('analytics', () => {
  it('shows totals, coverage and a table view for each chart', async () => {
    vi.stubGlobal(
      'ResizeObserver',
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    )
    mockApi({ '/api/v1/statistics': () => statistics, '/api/v1/graph/stats': () => ({ build_id: 1, built_at: null, nodes: {}, edges: {}, inferred_edges: 0, isolated_nodes: {} }) })
    renderApp('/analytics')
    expect(await screen.findByText('Enrichment coverage')).toBeInTheDocument()
    expect(screen.getByText(/Computed .*2026.*recomputed after the data changes/)).toBeInTheDocument()
    expect(screen.getByText('32,101 direct · 7,224 inferred')).toBeInTheDocument()
    expect(screen.getByRole('meter', { name: 'Any linked entity' })).toHaveAttribute('aria-valuenow', '4505')
    const card = screen.getByRole('heading', { name: 'Phase' }).closest('section')!
    fireEvent.click(within(card).getByRole('button', { name: 'Table' }))
    expect(within(card).getByText('No phase listed')).toBeInTheDocument()
    expect(within(card).getByText('20.9%')).toBeInTheDocument()
    const drugs = screen.getByRole('heading', { name: 'Most tested drugs' }).closest('section')!
    fireEvent.click(within(drugs).getByRole('button', { name: 'Table' }))
    expect(within(drugs).getByRole('link', { name: 'PEMBROLIZUMAB' })).toHaveAttribute('href', '/graph?node=drug%3ACHEMBL3137343')
  })
})

describe('page changes', () => {
  it('a new page starts at the top with focus on its content; Back keeps the scroll position', async () => {
    const scrollTo = vi.fn()
    vi.stubGlobal('scrollTo', scrollTo)
    mockApi({
      '/api/v1/search': () => searchResponse,
      '/api/v1/trials/NCT00000001': () => trialDetail,
      '/api/v1/trials/NCT00000001/entities': () => trialEntities,
    })
    renderApp('/?q=pembrolizumab')
    fireEvent.click(await screen.findByRole('link', { name: 'Pembrolizumab in advanced lung cancer' }))
    await waitFor(() => expect(location()).toBe('/trials/NCT00000001'))
    expect(scrollTo).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('main')).toHaveFocus()

    // the Back button goes back in history only when there is history (jsdom reports none)
    vi.spyOn(window.history, 'length', 'get').mockReturnValue(2)
    fireEvent.click(await screen.findByRole('button', { name: '← Back' }))
    await waitFor(() => expect(location()).toBe('/?q=pembrolizumab'))
    expect(screen.getByRole('main')).toHaveFocus()
    expect(scrollTo).toHaveBeenCalledTimes(1)
  })
})
