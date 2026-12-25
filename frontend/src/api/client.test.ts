import { describe, expect, it } from 'vitest'
import { toQuery } from './client'

describe('toQuery', () => {
  it('drops empty values and repeats array params', () => {
    expect(toQuery({ q: 'kras', phase: ['PHASE2', 'PHASE3'], page: 1, empty: '', missing: undefined })).toBe(
      '?q=kras&phase=PHASE2&phase=PHASE3&page=1',
    )
  })
  it('returns an empty string when there are no params', () => {
    expect(toQuery({})).toBe('')
  })
})
