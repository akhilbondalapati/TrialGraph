import { describe, expect, it } from 'vitest'
import { yAxisWidth } from './axis'

describe('yAxisWidth', () => {
  it('fits six-digit ticks at full-corpus scale', () => {
    // 85,945 trials in the largest band: the top tick is 100,000 (7 characters)
    expect(yAxisWidth([85945, 38278])).toBeGreaterThanOrEqual(52)
  })

  it('stays narrow for small counts', () => {
    expect(yAxisWidth([4, 12])).toBe(36)
  })
})
