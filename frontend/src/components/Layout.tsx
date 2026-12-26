import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { NavLink, Outlet, useLocation, useNavigationType } from 'react-router-dom'
import { apiGet } from '../api/client'

interface Readiness {
  status: string
  checks: Record<string, string>
}

const navClass = ({ isActive }: { isActive: boolean }) =>
  `px-3 py-1.5 rounded-md text-sm transition-colors ${
    isActive ? 'bg-ink-100 text-ink-950 font-medium' : 'text-ink-500 hover:text-ink-900'
  }`

export function Layout() {
  const ready = useQuery({
    queryKey: ['ready'],
    queryFn: ({ signal }) => apiGet<Readiness>('/ready', {}, signal),
    refetchInterval: 30_000,
    retry: false,
  })
  const ok = ready.data?.status === 'ok'
  // On a page change (not a query or filter change), move focus to the new page's content so
  // keyboard and screen-reader users start there instead of at the old focus position. A new
  // page starts at the top; Back/Forward (POP) keep the browser's restored scroll position.
  const { pathname } = useLocation()
  const navigationType = useNavigationType()
  const main = useRef<HTMLElement>(null)
  const firstPath = useRef(pathname)
  useEffect(() => {
    if (pathname !== firstPath.current) {
      firstPath.current = ''
      main.current?.focus({ preventScroll: true })
      if (navigationType !== 'POP') window.scrollTo(0, 0)
    }
    // only a path change moves focus; navigationType is read with it
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname])
  return (
    <div className="min-h-screen flex flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:z-50 focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:text-accent-700 focus:shadow"
      >
        Skip to main content
      </a>
      <header className="border-b border-ink-100 bg-white">
        <div className="mx-auto max-w-7xl px-6 h-14 flex items-center gap-6">
          <NavLink to="/" className="flex items-center gap-2 font-semibold tracking-tight text-ink-950">
            <span aria-hidden className="inline-block size-2.5 rounded-sm bg-accent-600" />
            TrialGraph
          </NavLink>
          <nav className="flex gap-1" aria-label="Primary">
            <NavLink to="/" end className={navClass}>Search</NavLink>
            <NavLink to="/graph" className={navClass}>Graph</NavLink>
            <NavLink to="/analytics" className={navClass}>Analytics</NavLink>
          </nav>
          <span className="ml-auto flex items-center gap-2 text-xs text-ink-500" role="status">
            <span className={`size-2 rounded-full ${ready.isPending ? 'bg-ink-300' : ok ? 'bg-emerald-500' : 'bg-red-500'}`} />
            {ready.isPending ? 'Connecting…' : ok ? 'API ready' : 'API unavailable'}
          </span>
        </div>
      </header>
      <main id="main" ref={main} tabIndex={-1} className="flex-1 focus:outline-none">
        <Outlet />
      </main>
      <footer className="border-t border-ink-100 text-xs text-ink-500">
        <div className="mx-auto max-w-7xl px-6 py-4">
          Research tool over public data from ClinicalTrials.gov, PubMed and Open Targets. Not medical advice.
        </div>
      </footer>
    </div>
  )
}
