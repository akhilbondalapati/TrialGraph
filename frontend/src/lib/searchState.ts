/**
 * Search workspace state lives in the URL, so every result list is shareable and the
 * back button works. These functions are the only place that knows the parameter names.
 */

export type Mode = 'hybrid' | 'lexical' | 'semantic'
export const MODES: Mode[] = ['hybrid', 'lexical', 'semantic']

export const LIST_FILTERS = ['phase', 'status', 'study_type', 'country', 'condition', 'intervention', 'sponsor'] as const
export type ListFilter = (typeof LIST_FILTERS)[number]

export interface SearchState {
  q: string
  mode: Mode
  page: number
  entities: boolean
  /** extract phase / status / location constraints from q (API default) */
  parse: boolean
  filters: Record<ListFilter, string[]>
  start_from: string
  start_to: string
  has_results: '' | 'true' | 'false'
}

export const PAGE_SIZE = 20

export function emptyFilters(): Record<ListFilter, string[]> {
  return Object.fromEntries(LIST_FILTERS.map((k) => [k, []])) as unknown as Record<ListFilter, string[]>
}

export function fromParams(p: URLSearchParams): SearchState {
  const mode = p.get('mode')
  const page = Number(p.get('page') ?? '1')
  const hr = p.get('has_results')
  const filters = emptyFilters()
  for (const k of LIST_FILTERS) filters[k] = p.getAll(k).filter(Boolean)
  return {
    q: p.get('q') ?? '',
    mode: MODES.includes(mode as Mode) ? (mode as Mode) : 'hybrid',
    page: Number.isInteger(page) && page > 0 ? page : 1,
    // the API default is on; only an explicit "0" turns it off
    entities: p.get('entities') !== '0',
    parse: p.get('parse') !== '0',
    filters,
    start_from: p.get('start_from') ?? '',
    start_to: p.get('start_to') ?? '',
    has_results: hr === 'true' || hr === 'false' ? hr : '',
  }
}

/** Compact URL: defaults are omitted. */
export function toParams(s: SearchState): URLSearchParams {
  const p = new URLSearchParams()
  if (s.q) p.set('q', s.q)
  if (s.mode !== 'hybrid') p.set('mode', s.mode)
  if (s.page > 1) p.set('page', String(s.page))
  if (!s.entities) p.set('entities', '0')
  if (!s.parse) p.set('parse', '0')
  for (const k of LIST_FILTERS) s.filters[k].forEach((v) => p.append(k, v))
  if (s.start_from) p.set('start_from', s.start_from)
  if (s.start_to) p.set('start_to', s.start_to)
  if (s.has_results) p.set('has_results', s.has_results)
  return p
}

export function toApiParams(s: SearchState): Record<string, string | number | boolean | string[]> {
  const out: Record<string, string | number | boolean | string[]> = {
    q: s.q,
    mode: s.mode,
    page: s.page,
    page_size: PAGE_SIZE,
    entities: s.entities,
    parse: s.parse,
  }
  for (const k of LIST_FILTERS) if (s.filters[k].length) out[k] = s.filters[k]
  if (s.start_from) out.start_from = s.start_from
  if (s.start_to) out.start_to = s.start_to
  if (s.has_results) out.has_results = s.has_results
  return out
}

export function activeFilterCount(s: SearchState): number {
  return (
    LIST_FILTERS.reduce((n, k) => n + s.filters[k].length, 0) +
    (s.start_from ? 1 : 0) +
    (s.start_to ? 1 : 0) +
    (s.has_results ? 1 : 0)
  )
}

/** Any change other than paging sends the user back to page 1. */
export function update(s: SearchState, patch: Partial<SearchState>): SearchState {
  return { ...s, page: 1, ...patch }
}

export function toggleValue(s: SearchState, key: ListFilter, value: string): SearchState {
  const cur = s.filters[key]
  const next = cur.includes(value) ? cur.filter((v) => v !== value) : [...cur, value]
  return update(s, { filters: { ...s.filters, [key]: next } })
}
