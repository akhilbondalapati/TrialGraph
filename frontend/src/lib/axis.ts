import { fmtInt } from './format'

/** Y-axis width that fits the longest tick label (e.g. "100,000") at the 11px tick size. */
export function yAxisWidth(counts: number[]): number {
  const max = counts.reduce((m, c) => Math.max(m, c), 0)
  // Ticks are "nice" numbers at or above the max, so allow one extra digit plus its separator.
  return Math.max(36, 10 + 7 * (fmtInt(max * 10).length - 1))
}
