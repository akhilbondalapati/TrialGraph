import { QueryClient } from '@tanstack/react-query'
import { ApiError } from './client'

/** Retry only what can succeed later: rate limits, server errors and network failures. */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (failureCount >= 3) return false
  if (error instanceof ApiError) return error.status === 429 || error.status >= 500
  return true
}

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: { queries: { staleTime: 60_000, refetchOnWindowFocus: false, retry: shouldRetry } },
  })
}
