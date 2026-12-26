import { describe, expect, it } from 'vitest'
import { ApiError } from './client'
import { shouldRetry } from './queryClient'

describe('shouldRetry', () => {
  it('does not retry requests that cannot succeed', () => {
    for (const status of [400, 404, 405, 422]) expect(shouldRetry(0, new ApiError(status, 'x', 'x'))).toBe(false)
  })
  it('retries rate limits, server errors and network failures, at most three times', () => {
    for (const status of [429, 500, 503, 504]) expect(shouldRetry(0, new ApiError(status, 'x', 'x'))).toBe(true)
    expect(shouldRetry(0, new TypeError('Failed to fetch'))).toBe(true)
    expect(shouldRetry(3, new ApiError(503, 'x', 'x'))).toBe(false)
  })
})
