import { describe, expect, it } from 'vitest'
import { fromParams, toApiParams, toggleValue, toParams, update } from './searchState'

describe('search URL state', () => {
  it('round-trips and omits defaults', () => {
    const p = new URLSearchParams('q=kras&mode=lexical&page=3&entities=0&phase=PHASE2&phase=PHASE3&has_results=true')
    const s = fromParams(p)
    expect(s.q).toBe('kras')
    expect(s.filters.phase).toEqual(['PHASE2', 'PHASE3'])
    expect(s.entities).toBe(false)
    expect(toParams(s).toString()).toBe(p.toString())
    expect(toParams(fromParams(new URLSearchParams('q=x'))).toString()).toBe('q=x')
  })

  it('defaults entity ranking and query parsing on, like the API', () => {
    const s = fromParams(new URLSearchParams(''))
    expect(s.entities).toBe(true)
    expect(s.parse).toBe(true)
    expect(s.mode).toBe('hybrid')
    expect(toApiParams(s)).toMatchObject({ entities: true, parse: true, page: 1, page_size: 20 })
  })

  it('rejects invalid mode and page', () => {
    const s = fromParams(new URLSearchParams('mode=magic&page=-2'))
    expect(s.mode).toBe('hybrid')
    expect(s.page).toBe(1)
  })

  it('returns to page 1 on any change except paging', () => {
    const s = fromParams(new URLSearchParams('q=x&page=4'))
    expect(toggleValue(s, 'status', 'RECRUITING').page).toBe(1)
    expect(update(s, { mode: 'lexical' }).page).toBe(1)
    const t = toggleValue(toggleValue(s, 'country', 'Spain'), 'country', 'Spain')
    expect(t.filters.country).toEqual([])
  })
})
