import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { useEffect } from 'react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { vi } from 'vitest'
import { AppRoutes } from '../App'

export type Handler = (url: URL) => unknown

/**
 * Replace fetch with a router over test fixtures. Unmatched paths return 404 with the
 * API's error envelope; every request is recorded for assertions.
 */
export function mockApi(routes: Record<string, Handler>) {
  const calls: URL[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), 'http://test')
    calls.push(url)
    if (url.pathname === '/ready') return json({ status: 'ok', checks: {} })
    const handler = routes[url.pathname]
    if (!handler) return json({ error: { code: 'not_found', message: `no fixture for ${url.pathname}` } }, 404)
    return json(handler(url))
  })
  vi.stubGlobal('fetch', fetchMock)
  return calls
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
}

let currentLocation = ''
function LocationProbe() {
  const loc = useLocation()
  useEffect(() => {
    currentLocation = loc.pathname + loc.search
  }, [loc])
  return null
}
export const location = () => currentLocation

export function renderApp(route: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        <LocationProbe />
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
