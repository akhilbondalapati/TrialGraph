import type { KeyboardEvent, ReactNode } from 'react'
import { ApiError } from '../api/client'
import { humanize, phaseLabel, statusTone, type StatusTone } from '../lib/format'
import { nodeTypeMeta } from '../lib/graph'
import { isWebUrl } from '../lib/url'

const TONES: Record<StatusTone, string> = {
  open: 'bg-emerald-50 text-emerald-800 ring-emerald-600/20',
  active: 'bg-sky-50 text-sky-800 ring-sky-600/20',
  done: 'bg-ink-100 text-ink-700 ring-ink-500/20',
  stopped: 'bg-red-50 text-red-800 ring-red-600/20',
  unknown: 'bg-amber-50 text-amber-800 ring-amber-600/20',
}

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`inline-flex items-center rounded px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[statusTone(status)]}`}>
      {humanize(status)}
    </span>
  )
}

export function PhaseBadges({ phases }: { phases: string[] }) {
  if (!phases.length) return null
  return (
    <span className="inline-flex items-center rounded bg-white px-1.5 py-0.5 text-xs text-ink-700 ring-1 ring-inset ring-ink-100">
      {phases.map(phaseLabel).join(' / ')}
    </span>
  )
}

const GLYPHS: Record<string, string> = {
  'round-rectangle': 'M2 1h6a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H2a1 1 0 0 1-1-1V2a1 1 0 0 1 1-1z',
  ellipse: 'M5 1a4 4 0 1 1 0 8a4 4 0 1 1 0-8z',
  diamond: 'M5 0.5L9.5 5L5 9.5L0.5 5z',
  hexagon: 'M2.5 1h5L10 5l-2.5 4h-5L0 5z',
  triangle: 'M5 0.8L9.6 9H0.4z',
}

/** Node-type marker: the graph's colour and shape, so identity never rests on colour alone. */
export function TypeDot({ type, size = 10 }: { type: string; size?: number }) {
  const m = nodeTypeMeta(type)
  return (
    <svg aria-hidden width={size} height={size} viewBox="0 0 10 10" className="shrink-0">
      <path d={GLYPHS[m.shape] ?? GLYPHS.ellipse} fill={m.color} />
    </svg>
  )
}

export function EntityChip({ type, children, title }: { type: string; children: ReactNode; title?: string }) {
  return (
    <span
      title={title}
      className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-white px-2 py-0.5 text-xs text-ink-900 ring-1 ring-inset ring-ink-100"
    >
      <TypeDot type={type} />
      <span className="sr-only">{nodeTypeMeta(type).label}: </span>
      <span className="truncate">{children}</span>
    </span>
  )
}

export function InferredBadge({ inferred }: { inferred: boolean }) {
  return inferred ? (
    <span
      title="Derived by TrialGraph from other edges; not asserted by any source"
      className="rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 ring-1 ring-inset ring-amber-600/20"
    >
      inferred
    </span>
  ) : (
    <span
      title="Asserted by a source record"
      className="rounded bg-emerald-50 px-1.5 py-0.5 text-[11px] font-medium text-emerald-800 ring-1 ring-inset ring-emerald-600/20"
    >
      direct
    </span>
  )
}

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 py-8 text-sm text-ink-500">
      <span aria-hidden className="size-4 animate-spin rounded-full border-2 border-ink-100 border-t-accent-600" />
      {label}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg =
    error instanceof ApiError
      ? error.status === 404
        ? error.message
        : `${error.message} (HTTP ${error.status})`
      : error instanceof Error
        ? error.message
        : 'Something went wrong.'
  return (
    <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
      {msg}
      {onRetry && (
        <button onClick={onRetry} className="ml-3 font-medium underline underline-offset-2">
          Retry
        </button>
      )}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-md border border-dashed border-ink-100 px-4 py-8 text-center text-sm text-ink-500">{children}</div>
}

export function ExternalLink({ href, children, className = '' }: { href: string; children: ReactNode; className?: string }) {
  // URLs come from source data; anything but http(s) (javascript:, data:, relative) stays text
  if (!isWebUrl(href)) return <span className={className}>{children}</span>
  return (
    <a href={href} target="_blank" rel="noreferrer noopener" className={`text-accent-700 hover:underline ${className}`}>
      {children}
      <span aria-hidden> ↗</span>
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  )
}

export function Card({ title, children, actions, className = '' }: { title?: ReactNode; children: ReactNode; actions?: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-ink-100 bg-white ${className}`}>
      {(title || actions) && (
        <header className="flex items-center gap-3 border-b border-ink-100 px-4 py-2.5">
          {title && <h2 className="text-sm font-semibold text-ink-950">{title}</h2>}
          <div className="ml-auto">{actions}</div>
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T
  options: { value: T; label: string; title?: string }[]
  onChange: (v: T) => void
  label: string
}) {
  // ARIA radio group: one tab stop (the checked option); arrow keys move and select
  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]
    if (!step) return
    e.preventDefault()
    const i = options.findIndex((o) => o.value === value)
    const next = (i + step + options.length) % options.length
    onChange(options[next].value)
    const buttons = e.currentTarget.querySelectorAll<HTMLButtonElement>('[role="radio"]')
    buttons[next]?.focus()
  }
  return (
    <div role="radiogroup" aria-label={label} onKeyDown={onKeyDown} className="inline-flex rounded-md bg-ink-100 p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={value === o.value}
          tabIndex={value === o.value ? 0 : -1}
          title={o.title}
          onClick={() => onChange(o.value)}
          className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
            value === o.value ? 'bg-white text-ink-950 shadow-sm' : 'text-ink-700 hover:text-ink-950'
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Toggle({ checked, onChange, label, hint }: { checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string }) {
  return (
    <label className="flex cursor-pointer items-start gap-2 text-sm text-ink-700">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 accent-accent-600" />
      <span>
        {label}
        {hint && <span className="block text-xs text-ink-500">{hint}</span>}
      </span>
    </label>
  )
}

export function Pagination({ page, pages, onPage }: { page: number; pages: number; onPage: (p: number) => void }) {
  if (pages <= 1) return null
  const btn = 'rounded-md px-3 py-1.5 text-sm ring-1 ring-inset ring-ink-100 bg-white disabled:opacity-40 hover:bg-ink-50'
  return (
    <nav aria-label="Pagination" className="flex items-center justify-center gap-3 py-4">
      <button className={btn} disabled={page <= 1} onClick={() => onPage(page - 1)}>
        Previous
      </button>
      <span className="text-sm text-ink-500">
        Page {page} of {pages}
      </span>
      <button className={btn} disabled={page >= pages} onClick={() => onPage(page + 1)}>
        Next
      </button>
    </nav>
  )
}
