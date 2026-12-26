import { QueryClientProvider } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import { makeQueryClient } from './api/queryClient'
import { Layout } from './components/Layout'
import { Spinner } from './components/ui'
import { SearchPage } from './pages/SearchPage'
import { TrialPage } from './pages/TrialPage'
import { useDocumentTitle } from './lib/useDocumentTitle'

// Cytoscape and Recharts are large; load them only on the pages that use them.
const GraphPage = lazy(() => import('./pages/GraphPage').then((m) => ({ default: m.GraphPage })))
const AnalyticsPage = lazy(() => import('./pages/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage })))

const queryClient = makeQueryClient()

export function AppRoutes() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-7xl px-6"><Spinner /></div>}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<SearchPage />} />
          <Route path="trials/:nctId" element={<TrialPage />} />
          <Route path="graph" element={<GraphPage />} />
          <Route path="analytics" element={<AnalyticsPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  )
}

function NotFound() {
  useDocumentTitle('Page not found')
  return (
    <div className="mx-auto max-w-7xl px-6 py-16">
      <h1 className="text-xl font-semibold text-ink-950">Page not found</h1>
      <Link to="/" className="mt-2 inline-block text-sm text-accent-700 hover:underline">
        Back to search
      </Link>
    </div>
  )
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  )
}
