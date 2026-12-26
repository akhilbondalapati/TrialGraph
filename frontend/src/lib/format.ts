/** Display helpers. Registry codes stay the source of truth; these only render them. */

const PHASE_LABELS: Record<string, string> = {
  EARLY_PHASE1: 'Early phase 1',
  PHASE1: 'Phase 1',
  PHASE2: 'Phase 2',
  PHASE3: 'Phase 3',
  PHASE4: 'Phase 4',
  NA: 'Not applicable',
}

export const PHASES = [...Object.keys(PHASE_LABELS), 'NONE']

export function phaseLabel(code: string): string {
  if (code === 'NONE') return 'No phase listed'
  if (code.includes('/')) return code.split('/').map(phaseLabel).join(' / ')
  return PHASE_LABELS[code] ?? humanize(code)
}

/** ClinicalTrials.gov overall statuses, grouped for display. */
export const STATUS_GROUPS: { label: string; tone: StatusTone; codes: string[] }[] = [
  { label: 'Open', tone: 'open', codes: ['RECRUITING', 'NOT_YET_RECRUITING', 'ENROLLING_BY_INVITATION', 'AVAILABLE'] },
  { label: 'Ongoing', tone: 'active', codes: ['ACTIVE_NOT_RECRUITING'] },
  { label: 'Closed', tone: 'done', codes: ['COMPLETED', 'APPROVED_FOR_MARKETING'] },
  {
    label: 'Stopped',
    tone: 'stopped',
    codes: ['TERMINATED', 'WITHDRAWN', 'SUSPENDED', 'NO_LONGER_AVAILABLE', 'TEMPORARILY_NOT_AVAILABLE'],
  },
  { label: 'Unknown', tone: 'unknown', codes: ['UNKNOWN', 'WITHHELD'] },
]

export type StatusTone = 'open' | 'active' | 'done' | 'stopped' | 'unknown'

export function statusTone(code: string): StatusTone {
  return STATUS_GROUPS.find((g) => g.codes.includes(code))?.tone ?? 'unknown'
}

export const STUDY_TYPES = ['INTERVENTIONAL', 'OBSERVATIONAL', 'EXPANDED_ACCESS']

/** RECRUITING → Recruiting, ACTIVE_NOT_RECRUITING → Active, not recruiting */
export function humanize(code: string): string {
  if (!code) return ''
  const special: Record<string, string> = { ACTIVE_NOT_RECRUITING: 'Active, not recruiting', NA: 'Not applicable' }
  if (special[code]) return special[code]
  const s = code.replaceAll('_', ' ').toLowerCase()
  return s.charAt(0).toUpperCase() + s.slice(1)
}

const nf = new Intl.NumberFormat('en-US')
export const fmtInt = (n: number | null | undefined): string => (n == null ? '–' : nf.format(n))

export function fmtPct(part: number, whole: number, digits = 0): string {
  if (!whole) return '–'
  return `${((100 * part) / whole).toFixed(digits)}%`
}

/** ISO date (YYYY-MM-DD) → "Mar 2019"; registry dates are often month precision. */
export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '–'
  const [y, m] = iso.split('-').map(Number)
  if (!y) return iso
  if (!m) return String(y)
  return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' })
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return '–'
  return new Date(iso).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })
}

export function truncate(s: string, n: number): string {
  return s.length <= n ? s : `${s.slice(0, n - 1).trimEnd()}…`
}

export function fmtConfidence(c: number): string {
  return c.toFixed(2)
}
