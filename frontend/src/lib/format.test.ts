import { describe, expect, it } from 'vitest'
import { fmtDate, humanize, phaseLabel } from './format'

describe('format', () => {
  it('labels phases, keeping no-phase and not-applicable apart', () => {
    expect(phaseLabel('PHASE1/PHASE2')).toBe('Phase 1 / Phase 2')
    expect(phaseLabel('NONE')).toBe('No phase listed')
    expect(phaseLabel('NA')).toBe('Not applicable')
  })
  it('humanizes registry codes', () => {
    expect(humanize('ACTIVE_NOT_RECRUITING')).toBe('Active, not recruiting')
    expect(humanize('NOT_YET_RECRUITING')).toBe('Not yet recruiting')
  })
  it('formats month-precision dates without timezone drift', () => {
    expect(fmtDate('2024-04-01')).toBe('Apr 2024')
    expect(fmtDate('2024')).toBe('2024')
    expect(fmtDate(null)).toBe('–')
  })
})
