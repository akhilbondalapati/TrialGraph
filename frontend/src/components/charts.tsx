/**
 * Chart building blocks for the analytics page (dataviz method: single-hue bars for a
 * single series, thin marks with rounded data ends, recessive grid, a hover tooltip on
 * every mark, and a table view for every chart).
 */
import { type ReactNode, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { yAxisWidth } from '../lib/axis'
import { fmtInt, fmtPct } from '../lib/format'

export const SERIES = '#2563eb' // validated with the inferred amber below (light surface)
export const INFERRED = '#d97706'
const INK_500 = '#5c6b89'
const GRID = '#e7ebf3'

export interface Datum {
  key: string
  count: number
  color?: string
  href?: string
}

export function ChartCard({
  title,
  note,
  data,
  total,
  keyLabel,
  children,
  renderKey,
}: {
  title: string
  note?: ReactNode
  data: Datum[]
  total?: number
  keyLabel: string
  children: ReactNode
  renderKey?: (d: Datum) => ReactNode
}) {
  const [table, setTable] = useState(false)
  return (
    <section className="rounded-lg border border-ink-100 bg-white">
      <header className="flex items-start gap-3 px-4 pt-3">
        <div>
          <h2 className="text-sm font-semibold text-ink-950">{title}</h2>
          {note && <p className="mt-0.5 text-xs text-ink-500">{note}</p>}
        </div>
        <button
          onClick={() => setTable((t) => !t)}
          aria-pressed={table}
          className="ml-auto shrink-0 rounded px-2 py-0.5 text-xs text-ink-500 ring-1 ring-inset ring-ink-100 hover:text-ink-900"
        >
          {table ? 'Chart' : 'Table'}
        </button>
      </header>
      <div className="p-4">
        {table ? (
          <div className="max-h-80 overflow-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-white text-xs text-ink-500">
                <tr>
                  <th className="py-1 pr-3 font-medium">{keyLabel}</th>
                  <th className="py-1 pr-3 text-right font-medium">Count</th>
                  {total != null && <th className="py-1 text-right font-medium">Share</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {data.map((d) => (
                  <tr key={d.key}>
                    <td className="py-1 pr-3">{renderKey ? renderKey(d) : d.key}</td>
                    <td className="py-1 pr-3 text-right tabular-nums">{fmtInt(d.count)}</td>
                    {total != null && <td className="py-1 text-right tabular-nums text-ink-500">{fmtPct(d.count, total, 1)}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          children
        )}
      </div>
    </section>
  )
}

function TooltipBox({ active, payload, total, unit }: { active?: boolean; payload?: { payload: Datum }[]; total?: number; unit: string }) {
  if (!active || !payload?.length) return null
  const d = payload[0].payload
  return (
    <div className="rounded-md border border-ink-100 bg-white px-2.5 py-1.5 text-xs shadow-md">
      <p className="font-medium text-ink-950">{d.key}</p>
      <p className="tabular-nums text-ink-700">
        {fmtInt(d.count)} {unit}
        {total ? ` · ${fmtPct(d.count, total, 1)}` : ''}
      </p>
      {d.href && <p className="text-ink-500">Click to open in the graph</p>}
    </div>
  )
}

const tick = { fontSize: 11, fill: INK_500 }

/** Ranked categories: horizontal bars, longest at the top. */
export function HBars({
  data,
  total,
  unit = 'trials',
  onPick,
  labelWidth = 170,
  maxLabel = 26,
}: {
  data: Datum[]
  total?: number
  unit?: string
  onPick?: (d: Datum) => void
  labelWidth?: number
  maxLabel?: number
}) {
  const height = Math.max(120, data.length * 27 + 30)
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 0 }} barCategoryGap={2}>
        <CartesianGrid horizontal={false} stroke={GRID} />
        <XAxis type="number" tick={tick} axisLine={false} tickLine={false} tickFormatter={fmtInt} />
        <YAxis
          type="category"
          dataKey="key"
          width={labelWidth}
          tick={tick}
          axisLine={false}
          tickLine={false}
          interval={0}
          tickFormatter={(v: string) => (v.length > maxLabel ? `${v.slice(0, maxLabel - 1)}…` : v)}
        />
        <Tooltip cursor={{ fill: '#f5f7fb' }} content={<TooltipBox total={total} unit={unit} />} isAnimationActive={false} />
        <Bar
          dataKey="count"
          radius={[0, 4, 4, 0]}
          maxBarSize={16}
          isAnimationActive={false}
          onClick={onPick ? (entry) => onPick((entry as unknown as { payload: Datum }).payload) : undefined}
          cursor={onPick ? 'pointer' : undefined}
        >
          {data.map((d) => (
            <Cell key={d.key} fill={d.color ?? SERIES} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

/** Ordered categories (years, size bands, phases): vertical columns. */
export function VBars({ data, total, unit = 'trials', height = 220 }: { data: Datum[]; total?: number; unit?: string; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 0 }} barCategoryGap={2}>
        <CartesianGrid vertical={false} stroke={GRID} />
        <XAxis dataKey="key" tick={tick} axisLine={{ stroke: GRID }} tickLine={false} minTickGap={8} />
        <YAxis tick={tick} axisLine={false} tickLine={false} width={yAxisWidth(data.map((d) => d.count))} tickFormatter={fmtInt} />
        <Tooltip cursor={{ fill: '#f5f7fb' }} content={<TooltipBox total={total} unit={unit} />} isAnimationActive={false} />
        <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={36} isAnimationActive={false}>
          {data.map((d) => (
            <Cell key={d.key} fill={d.color ?? SERIES} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

export function StatTile({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <div className="rounded-lg border border-ink-100 bg-white px-4 py-3">
      <p className="text-xs text-ink-500">{label}</p>
      <p className="mt-0.5 text-2xl font-semibold tabular-nums tracking-tight text-ink-950">{fmtInt(value)}</p>
      {hint && <p className="mt-0.5 text-xs text-ink-500">{hint}</p>}
    </div>
  )
}

export function Meter({ label, part, whole, hint }: { label: string; part: number; whole: number; hint?: string }) {
  const pct = whole ? (100 * part) / whole : 0
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="text-ink-700">{label}</span>
        <span className="tabular-nums text-ink-900">
          {fmtPct(part, whole)} <span className="text-xs text-ink-500">({fmtInt(part)})</span>
        </span>
      </div>
      <div
        className="mt-1 h-2 rounded-full bg-ink-100"
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={whole}
        aria-valuenow={part}
      >
        <div className="h-2 rounded-full" style={{ width: `${pct}%`, background: SERIES }} />
      </div>
      {hint && <p className="mt-0.5 text-xs text-ink-500">{hint}</p>}
    </div>
  )
}
