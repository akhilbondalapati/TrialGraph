import { type ReactNode, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useSearch } from '../api/hooks'
import type { Facets, QueryInterpretation, SearchResponse, SearchResult } from '../api/schema'
import { ErrorState, ExternalLink, EntityChip, Pagination, PhaseBadges, Segmented, Spinner, StatusBadge, Toggle } from '../components/ui'
import { fmtDate, fmtInt, humanize, phaseLabel, PHASES, STATUS_GROUPS, STUDY_TYPES, truncate } from '../lib/format'
import { nodeTypeMeta } from '../lib/graph'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import {
  activeFilterCount,
  emptyFilters,
  fromParams,
  LIST_FILTERS,
  type ListFilter,
  type Mode,
  PAGE_SIZE,
  type SearchState,
  toApiParams,
  toggleValue,
  toParams,
  update,
} from '../lib/searchState'

const EXAMPLES = [
  'Keytruda in lung cancer',
  'PARP inhibitor ovarian cancer',
  'GLP-1 receptor agonist for obesity',
  'phase 3 Alzheimer disease recruiting in the United States',
  'exercise training in heart failure',
]

const MODE_OPTIONS: { value: Mode; label: string; title: string }[] = [
  { value: 'hybrid', label: 'Hybrid', title: 'Keyword and embedding retrieval, fused by rank (default)' },
  { value: 'lexical', label: 'Keyword', title: 'Weighted full-text search only' },
  { value: 'semantic', label: 'Semantic', title: 'Embedding similarity only' },
]

export function SearchPage() {
  const [params, setParams] = useSearchParams()
  const state = fromParams(params)
  const enabled = state.q.trim().length > 0 || activeFilterCount(state) > 0
  const search = useSearch(toApiParams(state), enabled)
  const set = (next: SearchState) => setParams(toParams(next))
  useDocumentTitle(state.q.trim() ? `${truncate(state.q.trim(), 60)} – Search` : 'Search')

  return (
    <div className="mx-auto max-w-7xl px-6 py-6">
      <SearchBar key={state.q} state={state} onSubmit={(q) => set(update(state, { q }))} />
      <div className="mt-6 grid gap-6 lg:grid-cols-[16rem_1fr]">
        <FilterPanel state={state} facets={search.data?.facets ?? null} fromQuery={queryFilters(search.data?.query)} set={set} />
        <div className="min-w-0">
          {!enabled ? (
            <Welcome onPick={(q) => set(update(state, { q }))} />
          ) : search.isError ? (
            <ErrorState error={search.error} onRetry={() => search.refetch()} />
          ) : !search.data ? (
            <Spinner label="Searching…" />
          ) : (
            <Results data={search.data} state={state} set={set} stale={search.isPlaceholderData} />
          )}
        </div>
      </div>
    </div>
  )
}

function SearchBar({ state, onSubmit }: { state: SearchState; onSubmit: (q: string) => void }) {
  const [text, setText] = useState(state.q)
  return (
    <form
      role="search"
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit(text.trim())
      }}
      className="flex flex-wrap items-center gap-3"
    >
      <label htmlFor="q" className="sr-only">
        Search clinical trials
      </label>
      <input
        id="q"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Search trials: drugs, genes, diseases, phase, status, location…"
        maxLength={300}
        className="min-w-0 flex-1 rounded-lg border border-ink-100 bg-white px-4 py-2.5 text-base shadow-sm placeholder:text-ink-500 focus:border-accent-600"
      />
      <button type="submit" className="rounded-lg bg-accent-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-accent-700">
        Search
      </button>
    </form>
  )
}

function Welcome({ onPick }: { onPick: (q: string) => void }) {
  return (
    <div className="rounded-lg border border-ink-100 bg-white p-6">
      <h1 className="text-lg font-semibold text-ink-950">Search clinical trials</h1>
      <p className="mt-1 max-w-2xl text-sm text-ink-500">
        Natural-language queries over ClinicalTrials.gov records, matched by keywords, meaning and the drugs, genes and
        diseases the query names. Phase, status and location in the query become filters you can see and undo.
      </p>
      <p className="mt-4 text-xs font-medium uppercase tracking-wide text-ink-500">Try</p>
      <ul className="mt-2 flex flex-wrap gap-2">
        {EXAMPLES.map((q) => (
          <li key={q}>
            <button onClick={() => onPick(q)} className="rounded-full bg-ink-50 px-3 py-1 text-sm text-ink-700 ring-1 ring-inset ring-ink-100 hover:bg-accent-50">
              {q}
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Results({ data, state, set, stale }: { data: SearchResponse; state: SearchState; set: (s: SearchState) => void; stale: boolean }) {
  const pages = Math.ceil(data.total / PAGE_SIZE)
  return (
    <div className={stale ? 'opacity-60 transition-opacity' : ''} aria-busy={stale}>
      <div className="flex flex-wrap items-center gap-3">
        <Segmented label="Retrieval mode" value={state.mode} options={MODE_OPTIONS} onChange={(mode) => set(update(state, { mode }))} />
        <p className="text-sm text-ink-500" aria-live="polite">
          {data.total_is_estimate ? 'About ' : ''}
          <span className="font-medium text-ink-900">{fmtInt(data.total)}</span> {data.total === 1 ? 'trial' : 'trials'}
          <span className="ml-2 text-xs">· {Math.round(data.timing_ms.total ?? 0)} ms</span>
        </p>
      </div>
      <Interpretation query={data.query} state={state} set={set} />
      {data.results.length === 0 ? (
        <p className="mt-6 text-sm text-ink-500">No trials match. Try removing a filter or switching retrieval mode.</p>
      ) : (
        <ol className="mt-4 space-y-3">
          {data.results.map((r) => (
            <ResultCard key={r.trial.nct_id} r={r} />
          ))}
        </ol>
      )}
      <Pagination page={state.page} pages={pages} onPage={(page) => set({ ...state, page })} />
    </div>
  )
}

function Interpretation({ query, state, set }: { query: QueryInterpretation; state: SearchState; set: (s: SearchState) => void }) {
  const hasEntities = query.entities.length > 0
  if (!query.extracted.length && !hasEntities && state.parse) return null
  return (
    <div className="mt-4 space-y-2 rounded-lg border border-ink-100 bg-white px-4 py-3 text-sm">
      {query.extracted.length > 0 && (
        <p className="text-ink-700">
          <span className="text-ink-500">Filters read from your query: </span>
          {query.extracted.map((c, i) => (
            <span key={i} className="mr-2 inline-flex items-center gap-1 rounded bg-accent-50 px-1.5 py-0.5 text-xs text-accent-700">
              {humanize(c.kind)}: {c.values.map((v) => (c.kind === 'phase' ? phaseLabel(v) : humanize(v))).join(', ')}
              <span className="text-ink-500">(“{c.text}”)</span>
            </span>
          ))}
          <button className="text-xs text-accent-700 underline underline-offset-2" onClick={() => set(update(state, { parse: false }))}>
            search the words literally
          </button>
        </p>
      )}
      {!state.parse && (
        <p className="text-ink-700">
          Query words are searched literally.{' '}
          <button className="text-xs text-accent-700 underline underline-offset-2" onClick={() => set(update(state, { parse: true }))}>
            read filters from the query
          </button>
        </p>
      )}
      {hasEntities && (
        <div className="flex flex-wrap items-center gap-2 text-ink-700">
          <span className="text-ink-500">Recognized:</span>
          {query.entities.map((e) => (
            <Link key={e.key} to={`/graph?node=${encodeURIComponent(e.key)}`} title={`Open ${e.name} in the graph explorer`}>
              <EntityChip type={e.type} title={`${nodeTypeMeta(e.type).label}, matched “${e.matched}” (${humanize(e.alias_kind)})`}>
                {e.matched.toLowerCase() === e.name.toLowerCase() ? e.name : `${e.matched} → ${e.name}`}
              </EntityChip>
            </Link>
          ))}
          <span className="ml-auto">
            <Toggle
              checked={state.entities}
              onChange={(entities) => set(update(state, { entities }))}
              label="Rank by linked entities"
              hint={state.entities ? `Covers ${Math.round(100 * (query.entity_coverage ?? 0))}% of the query` : 'Off: text match only'}
            />
          </span>
        </div>
      )}
    </div>
  )
}

function ResultCard({ r }: { r: SearchResult }) {
  const t = r.trial
  const e = r.explanation
  return (
    <li className="rounded-lg border border-ink-100 bg-white p-4">
      <div className="flex flex-wrap items-center gap-2 text-xs text-ink-500">
        <span className="font-mono">{t.nct_id}</span>
        <StatusBadge status={t.overall_status} />
        <PhaseBadges phases={t.phases} />
        {t.has_results && <span className="rounded bg-ink-50 px-1.5 py-0.5 ring-1 ring-inset ring-ink-100">Has results</span>}
        <span className="ml-auto">#{r.rank}</span>
      </div>
      <h3 className="mt-1.5 text-base font-semibold leading-snug text-ink-950">
        <Link to={`/trials/${t.nct_id}`} className="hover:text-accent-700 hover:underline">
          {t.brief_title}
        </Link>
      </h3>
      <dl className="mt-2 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
        <Field label="Conditions">{truncate(t.conditions.join(', '), 140) || '–'}</Field>
        <Field label="Interventions">{truncate(t.interventions.map((i) => i.name).join(', '), 140) || '–'}</Field>
        <Field label="Sponsor">{t.lead_sponsor ?? '–'}</Field>
        <Field label="Start · enrollment">
          {fmtDate(t.start_date)} · {fmtInt(t.enrollment_count)}
          {t.countries.length > 0 && ` · ${t.countries.length === 1 ? t.countries[0] : `${t.countries.length} countries`}`}
        </Field>
      </dl>
      <details className="group mt-3 text-sm">
        <summary className="cursor-pointer select-none text-xs font-medium text-accent-700">Why this result</summary>
        <div className="mt-2 space-y-1.5 rounded-md bg-ink-50 p-3 text-xs text-ink-700">
          <p>
            {[
              e.lexical_rank != null && `keyword rank ${e.lexical_rank}`,
              e.semantic_rank != null && `semantic rank ${e.semantic_rank} (similarity ${e.semantic_similarity?.toFixed(2)})`,
              e.entity_rank != null && `entity rank ${e.entity_rank}`,
            ]
              .filter(Boolean)
              .join(' · ') || 'No retriever ranks reported.'}
            <span className="text-ink-500"> · fused score {r.score.toFixed(4)}</span>
          </p>
          {e.matched_terms.length > 0 && (
            <p>
              Matched terms:{' '}
              {e.matched_terms.map((m) => (
                <span key={m.term} className="mr-2">
                  <mark className="rounded bg-amber-100 px-0.5">{m.term}</mark> <span className="text-ink-500">in {m.fields.join(', ')}</span>
                </span>
              ))}
            </p>
          )}
          {e.entity_matches.map((m) => (
            <p key={m}>Entity: {m}</p>
          ))}
          {e.signals.length > 0 && <p className="text-ink-500">{e.signals.join(' · ')}</p>}
          <p>
            <ExternalLink href={t.source_url}>ClinicalTrials.gov record</ExternalLink>
          </p>
        </div>
      </details>
    </li>
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="inline text-ink-500">{label}: </dt>
      <dd className="inline text-ink-900">{children}</dd>
    </div>
  )
}

/** Filters the API read from the query text, keyed like the sidebar's filters. */
function queryFilters(q: QueryInterpretation | undefined): Partial<Record<ListFilter, string[]>> {
  const out: Partial<Record<ListFilter, string[]>> = {}
  for (const c of q?.extracted ?? []) {
    if ((LIST_FILTERS as readonly string[]).includes(c.kind)) out[c.kind as ListFilter] = [...(out[c.kind as ListFilter] ?? []), ...c.values]
  }
  return out
}

function FilterPanel({
  state,
  facets,
  fromQuery,
  set,
}: {
  state: SearchState
  facets: Facets | null
  fromQuery: Partial<Record<ListFilter, string[]>>
  set: (s: SearchState) => void
}) {
  const n = activeFilterCount(state)
  const countries = [...new Set([...(fromQuery.country ?? []), ...state.filters.country, ...Object.keys(facets?.country ?? {}).slice(0, 10)])]
  return (
    <aside aria-label="Filters" className="space-y-5 text-sm">
      <div className="flex items-center">
        <h2 className="font-semibold text-ink-950">Filters</h2>
        {n > 0 && (
          <button
            className="ml-auto text-xs text-accent-700 hover:underline"
            onClick={() => set(update(state, { filters: emptyFilters(), start_from: '', start_to: '', has_results: '' }))}
          >
            Clear {n}
          </button>
        )}
      </div>
      {facets && (
        <p className="text-xs text-ink-500">Counts are over the top {fmtInt(facets.pool_size)} ranked trials.</p>
      )}
      <CheckGroup title="Phase" k="phase" values={PHASES} label={phaseLabel} counts={facets?.phase} locked={fromQuery.phase} state={state} set={set} />
      <fieldset>
        <legend className="mb-1.5 text-xs font-medium uppercase tracking-wide text-ink-500">Status</legend>
        <div className="space-y-1.5">
          {STATUS_GROUPS.map((g) => (
            <CheckGroup key={g.label} sub={g.label} k="status" values={g.codes} label={humanize} counts={facets?.status} locked={fromQuery.status} state={state} set={set} hideZero />
          ))}
        </div>
      </fieldset>
      <CheckGroup title="Study type" k="study_type" values={STUDY_TYPES} label={humanize} counts={facets?.study_type} locked={fromQuery.study_type} state={state} set={set} />
      {countries.length > 0 && (
        <CheckGroup title="Country" k="country" values={countries} label={(c) => c} counts={facets?.country} locked={fromQuery.country} state={state} set={set} />
      )}
      {(['condition', 'intervention', 'sponsor'] as const).map((k) => (
        <TextFilter key={k} k={k} state={state} set={set} />
      ))}
      <fieldset>
        <legend className="mb-1.5 text-xs font-medium uppercase tracking-wide text-ink-500">Start date</legend>
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs text-ink-500">
            From
            <input type="date" value={state.start_from} onChange={(e) => set(update(state, { start_from: e.target.value }))} className="mt-0.5 w-full rounded border border-ink-100 bg-white px-1.5 py-1 text-xs text-ink-900" />
          </label>
          <label className="text-xs text-ink-500">
            To
            <input type="date" value={state.start_to} onChange={(e) => set(update(state, { start_to: e.target.value }))} className="mt-0.5 w-full rounded border border-ink-100 bg-white px-1.5 py-1 text-xs text-ink-900" />
          </label>
        </div>
      </fieldset>
      <label className="block text-xs font-medium uppercase tracking-wide text-ink-500">
        Results posted
        <select
          value={state.has_results}
          onChange={(e) => set(update(state, { has_results: e.target.value as SearchState['has_results'] }))}
          className="mt-1 block w-full rounded border border-ink-100 bg-white px-2 py-1 text-sm normal-case tracking-normal text-ink-900"
        >
          <option value="">Any</option>
          <option value="true">With results</option>
          <option value="false">Without results</option>
        </select>
      </label>
    </aside>
  )
}

function CheckGroup({
  title,
  sub,
  k,
  values,
  label,
  counts,
  locked = [],
  state,
  set,
  hideZero = false,
}: {
  title?: string
  /** small heading inside a larger fieldset */
  sub?: string
  k: ListFilter
  values: string[]
  label: (v: string) => string
  counts?: Record<string, number>
  /** values applied because the query text named them; shown checked, changed via the query */
  locked?: string[]
  state: SearchState
  set: (s: SearchState) => void
  hideZero?: boolean
}) {
  const selected = state.filters[k]
  const shown = hideZero && counts ? values.filter((v) => counts[v] || selected.includes(v) || locked.includes(v)) : values
  if (!shown.length) return null
  const body = (
    <ul className="space-y-0.5">
      {shown.map((v) => (
        <li key={v}>
          <label
            className="flex cursor-pointer items-center gap-2 rounded px-1 py-0.5 hover:bg-white"
            title={locked.includes(v) ? 'Read from your query; edit the query or search the words literally to remove it' : undefined}
          >
            <input
              type="checkbox"
              checked={selected.includes(v) || locked.includes(v)}
              disabled={locked.includes(v)}
              onChange={() => set(toggleValue(state, k, v))}
              className="accent-accent-600"
            />
            <span className="truncate text-ink-700">{label(v)}</span>
            {locked.includes(v) && <span className="text-[10px] text-accent-700">from query</span>}
            <span className="ml-auto text-xs tabular-nums text-ink-500">{counts ? fmtInt(counts[v] ?? 0) : ''}</span>
          </label>
        </li>
      ))}
    </ul>
  )
  if (!title)
    return sub ? (
      <div role="group" aria-label={sub}>
        <p className="px-1 text-[11px] text-ink-500">{sub}</p>
        {body}
      </div>
    ) : (
      body
    )
  return (
    <fieldset>
      <legend className="mb-1.5 text-xs font-medium uppercase tracking-wide text-ink-500">{title}</legend>
      {body}
    </fieldset>
  )
}

function TextFilter({ k, state, set }: { k: 'condition' | 'intervention' | 'sponsor'; state: SearchState; set: (s: SearchState) => void }) {
  const [text, setText] = useState('')
  const id = `f-${k}`
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-ink-500">
        {humanize(k)}
      </label>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const v = text.trim()
          if (v && !state.filters[k].includes(v)) set(toggleValue(state, k, v))
          setText('')
        }}
      >
        <input
          id={id}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={`Add ${k}… (Enter)`}
          className="w-full rounded border border-ink-100 bg-white px-2 py-1 text-sm placeholder:text-ink-500"
        />
      </form>
      {state.filters[k].length > 0 && (
        <ul className="mt-1.5 flex flex-wrap gap-1">
          {state.filters[k].map((v) => (
            <li key={v}>
              <button
                onClick={() => set(toggleValue(state, k, v))}
                className="rounded-full bg-accent-50 px-2 py-0.5 text-xs text-accent-700 hover:bg-red-50 hover:text-red-700"
                aria-label={`Remove ${k} filter ${v}`}
              >
                {v} ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
