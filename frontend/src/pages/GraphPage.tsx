import { useQueryClient } from '@tanstack/react-query'
import type { LayoutOptions } from 'cytoscape'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { apiGet } from '../api/client'
import { type GraphFilterParams, usePath, useSubgraph } from '../api/hooks'
import type { PathResponse, SubgraphResponse } from '../api/schema'
import { GraphCanvas, type Selection } from '../components/GraphCanvas'
import { EdgePanel, Legend, NodePanel } from '../components/GraphPanels'
import { NodePicker } from '../components/NodePicker'
import { Card, EntityChip, ErrorState, InferredBadge, Segmented, Spinner, Toggle, TypeDot } from '../components/ui'
import { fmtInt } from '../lib/format'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import {
  describeEdge,
  fromResponse,
  type GraphData,
  mergeGraph,
  NODE_TYPE_KEYS,
  NODE_TYPES,
  PATH_REASONS,
  pathHighlight,
  PREDICATE_KEYS,
  PREDICATES,
  shortLabel,
  toElements,
} from '../lib/graph'

const EXAMPLES: { label: string; node?: string; from?: string; to?: string }[] = [
  { label: 'PEMBROLIZUMAB (drug)', node: 'drug:CHEMBL3137343' },
  { label: 'KRAS (gene)', node: 'target:ENSG00000133703' },
  { label: 'Obesity (disease)', node: 'disease:MONDO_0011122' },
  { label: 'Path: SEMAGLUTIDE → Alzheimer disease', from: 'drug:CHEMBL2108724', to: 'disease:MONDO_0004975' },
]

type View = 'explore' | 'path'

function intParam(p: URLSearchParams, k: string, def: number, min: number, max: number) {
  const v = Number(p.get(k))
  return Number.isInteger(v) && v >= min && v <= max ? v : def
}

export function GraphPage() {
  useDocumentTitle('Knowledge graph')
  const [params, setParams] = useSearchParams()
  const view: View = params.get('view') === 'path' || (params.get('from') && !params.get('node')) ? 'path' : 'explore'
  const filters: GraphFilterParams = {
    include_inferred: params.get('inferred') === '1',
    node_type: params.getAll('type').length ? params.getAll('type') : undefined,
    predicate: params.getAll('pred').length ? params.getAll('pred') : undefined,
    min_confidence: params.get('minc') ? Number(params.get('minc')) : undefined,
  }

  function patch(changes: Record<string, string | string[] | null>) {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(changes)) {
      next.delete(k)
      if (Array.isArray(v)) v.forEach((x) => next.append(k, x))
      else if (v !== null && v !== '') next.set(k, v)
    }
    setParams(next)
  }

  return (
    <div className="mx-auto max-w-[96rem] px-6 py-6">
      <div className="flex flex-wrap items-center gap-4">
        <h1 className="text-lg font-semibold text-ink-950">Knowledge graph</h1>
        <Segmented<View>
          label="Explorer mode"
          value={view}
          options={[
            { value: 'explore', label: 'Neighbourhood' },
            { value: 'path', label: 'Connection' },
          ]}
          onChange={(v) => patch({ view: v === 'path' ? 'path' : null })}
        />
        <div className="ml-auto">
          <Legend />
        </div>
      </div>
      <p className="mt-1 max-w-3xl text-sm text-ink-500">
        Trials, diseases, drugs, genes and publications linked by source-asserted relationships. Edges TrialGraph derives itself
        are hidden unless you include them, and are drawn dashed. Click anything for its provenance; double-click a node to
        expand it.
      </p>
      <div className="mt-4 grid gap-4 xl:grid-cols-[17rem_1fr_22rem] lg:grid-cols-[17rem_1fr]">
        <aside className="space-y-4">
          {view === 'explore' ? (
            <ExploreControls params={params} patch={patch} />
          ) : (
            <PathControls params={params} patch={patch} />
          )}
          <FilterControls filters={filters} patch={patch} />
        </aside>
        {view === 'explore' ? (
          <Explorer params={params} filters={filters} patch={patch} />
        ) : (
          <PathView params={params} filters={filters} patch={patch} />
        )}
      </div>
    </div>
  )
}

type Patch = (c: Record<string, string | string[] | null>) => void

function ExploreControls({ params, patch }: { params: URLSearchParams; patch: Patch }) {
  return (
    <Card>
      <div className="space-y-3">
        <NodePicker label="Start from" value={params.get('node')} onSelect={(node) => patch({ node, view: null })} />
        <label className="block text-xs font-medium text-ink-700">
          Hops: {intParam(params, 'depth', 2, 1, 3)}
          <input
            type="range"
            min={1}
            max={3}
            value={intParam(params, 'depth', 2, 1, 3)}
            onChange={(e) => patch({ depth: e.target.value })}
            className="mt-1 block w-full accent-accent-600"
          />
        </label>
        <label className="block text-xs font-medium text-ink-700">
          Neighbours per node: {intParam(params, 'per', 25, 1, 200)}
          <input
            type="range"
            min={5}
            max={100}
            step={5}
            value={intParam(params, 'per', 25, 1, 200)}
            onChange={(e) => patch({ per: e.target.value })}
            className="mt-1 block w-full accent-accent-600"
          />
        </label>
        <label className="block text-xs font-medium text-ink-700">
          Max nodes
          <select
            value={intParam(params, 'max', 150, 2, 1000)}
            onChange={(e) => patch({ max: e.target.value })}
            className="mt-1 block w-full rounded border border-ink-100 bg-white px-2 py-1 text-sm"
          >
            {[50, 150, 300, 600, 1000].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
      </div>
    </Card>
  )
}

function PathControls({ params, patch }: { params: URLSearchParams; patch: Patch }) {
  return (
    <Card>
      <div className="space-y-3">
        <NodePicker label="From" value={params.get('from')} onSelect={(from) => patch({ from, view: 'path' })} />
        <NodePicker label="To" value={params.get('to')} onSelect={(to) => patch({ to, view: 'path' })} />
        {params.get('from') && params.get('to') && (
          <button className="text-xs text-accent-700 hover:underline" onClick={() => patch({ from: params.get('to'), to: params.get('from') })}>
            Swap ⇅
          </button>
        )}
        <label className="block text-xs font-medium text-ink-700">
          Max hops: {intParam(params, 'hops', 4, 1, 6)}
          <input
            type="range"
            min={1}
            max={6}
            value={intParam(params, 'hops', 4, 1, 6)}
            onChange={(e) => patch({ hops: e.target.value })}
            className="mt-1 block w-full accent-accent-600"
          />
        </label>
      </div>
    </Card>
  )
}

function FilterControls({ filters, patch }: { filters: GraphFilterParams; patch: Patch }) {
  const types = filters.node_type ?? []
  const preds = filters.predicate ?? []
  const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v])
  return (
    <Card title="Edge and node filters">
      <div className="space-y-4 text-sm">
        <Toggle
          checked={filters.include_inferred}
          onChange={(v) => patch({ inferred: v ? '1' : null })}
          label="Include inferred edges"
          hint="drug investigated for disease, derived from trials"
        />
        <fieldset>
          <legend className="mb-1 text-xs font-medium text-ink-700">Reach only (none = all)</legend>
          {NODE_TYPE_KEYS.map((t) => (
            <label key={t} className="flex items-center gap-2 py-0.5">
              <input type="checkbox" checked={types.includes(t)} onChange={() => patch({ type: toggle(types, t) })} className="accent-accent-600" />
              <TypeDot type={t} />
              {NODE_TYPES[t].plural}
            </label>
          ))}
        </fieldset>
        <fieldset>
          <legend className="mb-1 text-xs font-medium text-ink-700">Relationships (none = all)</legend>
          {PREDICATE_KEYS.filter((p) => filters.include_inferred || !PREDICATES[p].inferred).map((p) => (
            <label key={p} className="flex items-center gap-2 py-0.5" title={PREDICATES[p].source}>
              <input type="checkbox" checked={preds.includes(p)} onChange={() => patch({ pred: toggle(preds, p) })} className="accent-accent-600" />
              <span className="font-mono text-xs">{p}</span>
            </label>
          ))}
        </fieldset>
        <label className="block text-xs font-medium text-ink-700">
          Minimum confidence: {(filters.min_confidence ?? 0).toFixed(2)}
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={filters.min_confidence ?? 0}
            onChange={(e) => patch({ minc: Number(e.target.value) > 0 ? e.target.value : null })}
            className="mt-1 block w-full accent-accent-600"
          />
        </label>
      </div>
    </Card>
  )
}

const CONCENTRIC: LayoutOptions = {
  name: 'concentric',
  concentric: (n: { data: (k: string) => number }) => n.data('ring'),
  levelWidth: () => 1,
  minNodeSpacing: 14,
} as LayoutOptions

function Explorer({ params, filters, patch }: { params: URLSearchParams; filters: GraphFilterParams; patch: Patch }) {
  const seed = params.get('node')
  const opts = {
    ...filters,
    depth: intParam(params, 'depth', 2, 1, 3),
    max_nodes: intParam(params, 'max', 150, 2, 1000),
    per_node: intParam(params, 'per', 25, 1, 200),
  }
  const sub = useSubgraph(seed, opts)
  const qc = useQueryClient()
  // Expansions belong to one subgraph response; a new response discards them.
  const [expansion, setExpansion] = useState<{ base: SubgraphResponse; graph: GraphData; note: string } | null>(null)
  const [selection, setSelection] = useState<Selection>(null)
  const [expanding, setExpanding] = useState<string | null>(null)
  const [expandError, setExpandError] = useState<unknown>(null)

  const base = useMemo(() => (sub.data ? fromResponse(sub.data.nodes, sub.data.edges, sub.data.depth_of) : null), [sub.data])
  const graph = expansion && expansion.base === sub.data ? expansion.graph : base
  const elements = useMemo(() => (graph ? toElements(graph, seed ?? undefined) : []), [graph, seed])

  async function expand(key: string) {
    if (!graph || !sub.data) return
    setExpanding(key)
    setExpandError(null)
    try {
      const params = { node: key, depth: 1, max_nodes: 60, per_node: opts.per_node, ...filters }
      const res = await qc.fetchQuery({
        queryKey: ['subgraph', key, params],
        queryFn: ({ signal }) => apiGet<SubgraphResponse>('/api/v1/graph/subgraph', params, signal),
      })
      const before = graph.nodes.size
      const merged = mergeGraph(graph, fromResponse(res.nodes, res.edges, res.depth_of), key)
      const capped = res.limits.capped[key]
      setExpansion({
        base: sub.data,
        graph: merged,
        note: `Expanded ${shortLabel(res.nodes.find((n) => n.key === key) ?? graph.nodes.get(key)!)}: +${merged.nodes.size - before} nodes${
          capped ? ` (${fmtInt(capped)} neighbours, ${opts.per_node} shown)` : ''
        }.`,
      })
    } catch (e) {
      setExpandError(e)
    } finally {
      setExpanding(null)
    }
  }

  if (!seed) return <StartHere patch={patch} />
  if (sub.isError) return <ErrorState error={sub.error} onRetry={() => sub.refetch()} />
  if (!sub.data || !graph) return <Spinner label="Loading subgraph…" />

  const lim = sub.data.limits
  const cappedCount = Object.keys(lim.capped).length
  const labelOf = (k: string) => graph.nodes.get(k)?.label ?? k
  const selNode = selection?.kind === 'node' ? graph.nodes.get(selection.id) : undefined
  const selEdge = selection?.kind === 'edge' ? graph.edges.get(selection.id) : undefined

  return (
    <>
      <div className="flex min-w-0 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-500" aria-live="polite">
          <span>
            <span className="font-medium text-ink-900">{fmtInt(graph.nodes.size)}</span> nodes ·{' '}
            <span className="font-medium text-ink-900">{fmtInt(graph.edges.size)}</span> edges
          </span>
          {lim.truncated_nodes && <span className="text-amber-700">Node limit ({fmtInt(lim.max_nodes)}) reached: the neighbourhood is larger.</span>}
          {lim.truncated_edges && <span className="text-amber-700">Edge limit ({fmtInt(lim.max_edges)}) reached.</span>}
          {cappedCount > 0 && (
            <span title={Object.entries(lim.capped).map(([k, n]) => `${labelOf(k)}: ${n}`).join('\n')}>
              {cappedCount} {cappedCount === 1 ? 'node has' : 'nodes have'} more than {lim.per_node} neighbours; the strongest are shown.
            </span>
          )}
          {expansion?.base === sub.data && <span className="text-accent-700">{expansion.note}</span>}
          {expanding && <span>Expanding…</span>}
          {sub.isFetching && <span>Updating…</span>}
        </div>
        {expandError != null && <ErrorState error={expandError} />}
        <div className="h-[36rem]">
          <GraphCanvas
            label={`Graph around ${labelOf(seed)}: ${graph.nodes.size} nodes and ${graph.edges.size} edges. The node list beside it has the same content.`}
            elements={elements}
            layout={CONCENTRIC}
            selection={selection}
            onSelect={setSelection}
            onExpand={expand}
          />
        </div>
      </div>
      <aside className="space-y-4 lg:col-span-2 xl:col-span-1" aria-label="Details">
        <Card title="Details">
          {selNode ? (
            <NodePanel
              node={selNode}
              connections={connectionsOf(graph, selNode.key, labelOf)}
              onEdge={(id) => setSelection({ kind: 'edge', id })}
              actions={[
                ...(selNode.key !== seed ? [{ label: 'Center here', onClick: () => patch({ node: selNode.key }) }] : []),
                { label: 'Expand', onClick: () => expand(selNode.key) },
                ...(selNode.type === 'trial' ? [{ label: 'Trial page', to: `/trials/${selNode.key.slice(6)}` }] : []),
                ...(selNode.key !== seed ? [{ label: 'How is it connected?', onClick: () => patch({ view: 'path', from: seed, to: selNode.key }) }] : []),
              ]}
            />
          ) : selEdge ? (
            <EdgePanel edge={selEdge} labelOf={labelOf} />
          ) : (
            <p className="text-sm text-ink-500">Select a node or an edge.</p>
          )}
        </Card>
        <NodeList graph={graph} selection={selection} onSelect={setSelection} />
      </aside>
    </>
  )
}

function connectionsOf(graph: GraphData, key: string, labelOf: (k: string) => string) {
  return [...graph.edges.values()]
    .filter((e) => e.source === key || e.target === key)
    .map((e) => ({ id: e.id, text: describeEdge(e, labelOf), inferred: e.inferred }))
}

/** Text alternative to the canvas: every node, grouped by type, selectable by keyboard. */
function NodeList({ graph, selection, onSelect }: { graph: GraphData; selection: Selection; onSelect: (s: Selection) => void }) {
  const groups = NODE_TYPE_KEYS.map((t) => ({ t, nodes: [...graph.nodes.values()].filter((n) => n.type === t) })).filter((g) => g.nodes.length)
  return (
    <Card title="Nodes">
      <div className="max-h-72 space-y-2 overflow-auto text-sm">
        {groups.map(({ t, nodes }) => (
          <details key={t} open={nodes.length <= 12}>
            <summary className="cursor-pointer text-xs font-medium text-ink-700">
              {NODE_TYPES[t].plural} ({nodes.length})
            </summary>
            <ul className="mt-1 space-y-0.5">
              {nodes
                .sort((a, b) => b.degree - a.degree)
                .map((n) => (
                  <li key={n.key}>
                    <button
                      onClick={() => onSelect({ kind: 'node', id: n.key })}
                      aria-current={selection?.kind === 'node' && selection.id === n.key}
                      className={`w-full truncate rounded px-1.5 py-0.5 text-left text-xs hover:bg-ink-50 ${
                        selection?.kind === 'node' && selection.id === n.key ? 'bg-accent-50 text-accent-700' : 'text-ink-700'
                      }`}
                      title={n.label}
                    >
                      {n.type === 'trial' ? `${shortLabel(n)} · ${n.label}` : n.label}
                    </button>
                  </li>
                ))}
            </ul>
          </details>
        ))}
      </div>
    </Card>
  )
}

function StartHere({ patch }: { patch: Patch }) {
  return (
    <div className="lg:col-span-1 xl:col-span-2">
      <Card>
        <h2 className="font-semibold text-ink-950">Pick a starting point</h2>
        <p className="mt-1 text-sm text-ink-500">Search for a drug, gene or disease on the left, type an NCT id or PMID, or try:</p>
        <ul className="mt-3 flex flex-wrap gap-2">
          {EXAMPLES.map((ex) => (
            <li key={ex.label}>
              <button
                onClick={() => patch(ex.node ? { node: ex.node, view: null } : { view: 'path', from: ex.from!, to: ex.to! })}
                className="rounded-full bg-ink-50 px-3 py-1 text-sm text-ink-700 ring-1 ring-inset ring-ink-100 hover:bg-accent-50"
              >
                {ex.label}
              </button>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}

function PathView({ params, filters, patch }: { params: URLSearchParams; filters: GraphFilterParams; patch: Patch }) {
  const from = params.get('from')
  const to = params.get('to')
  const path = usePath(from, to, { ...filters, max_depth: intParam(params, 'hops', 4, 1, 6) })
  const [picked, setPicked] = useState<{ data: PathResponse; index: number } | null>(null)
  const [selection, setSelection] = useState<Selection>(null)
  const index = picked && picked.data === path.data ? picked.index : 0

  const graph = useMemo(() => (path.data ? fromResponse(path.data.nodes, path.data.edges) : null), [path.data])
  const layout = useMemo(
    () => ({ name: 'breadthfirst', roots: from ? [from] : undefined, directed: false, spacingFactor: 1.15 }) as LayoutOptions,
    [from],
  )
  const elements = useMemo(() => (graph ? toElements(graph, from ?? undefined) : []), [graph, from])
  const highlight = useMemo(() => pathHighlight(path.data?.paths[index]), [path.data, index])

  if (!from || !to) return <StartHere patch={patch} />
  if (path.isError) return <ErrorState error={path.error} onRetry={() => path.refetch()} />
  if (!path.data || !graph) return <Spinner label="Searching for connections…" />

  const d = path.data
  const labelOf = (k: string) => graph.nodes.get(k)?.label ?? k
  const selNode = selection?.kind === 'node' ? graph.nodes.get(selection.id) : undefined
  const selEdge = selection?.kind === 'edge' ? graph.edges.get(selection.id) : undefined

  return (
    <>
      <div className="flex min-w-0 flex-col gap-2">
        <div className="rounded-lg border border-ink-100 bg-white px-4 py-3 text-sm" aria-live="polite">
          <p className="text-ink-900">
            {d.found ? (
              <>
                <span className="font-medium">{fmtInt(d.total_shortest_paths)}</span> shortest {d.total_shortest_paths === 1 ? 'path' : 'paths'} of{' '}
                <span className="font-medium">{d.length}</span> {d.length === 1 ? 'hop' : 'hops'}
                {d.paths.length < d.total_shortest_paths && <span className="text-ink-500"> · top {d.paths.length} ranked by strength</span>}
              </>
            ) : (
              PATH_REASONS[d.reason] ?? d.reason
            )}
          </p>
          <p className="mt-0.5 text-xs text-ink-500">
            {d.exhaustive ? 'Exhaustive search' : 'Not exhaustive'} · {fmtInt(d.explored_edges)} edges explored · max {d.max_depth} hops
            {!filters.include_inferred && ' · inferred edges excluded'}
          </p>
        </div>
        {d.found && (
          <div className="h-[30rem]">
            <GraphCanvas
              label={`Connections from ${labelOf(from)} to ${labelOf(to)}. The path list below has the same content.`}
              elements={elements}
              layout={layout}
              highlight={highlight}
              selection={selection}
              onSelect={setSelection}
            />
          </div>
        )}
        {d.paths.length > 0 && (
          <Card title="Paths">
            <ol className="space-y-2">
              {d.paths.map((p, i) => (
                <li key={i}>
                  <button
                    onClick={() => setPicked({ data: d, index: i })}
                    aria-pressed={i === index}
                    className={`w-full rounded-md px-3 py-2 text-left ring-1 ring-inset ${i === index ? 'bg-accent-50 ring-accent-600/30' : 'ring-ink-100 hover:bg-ink-50'}`}
                  >
                    <span className="flex flex-wrap items-center gap-1.5 text-xs">
                      {p.nodes.map((k, j) => {
                        const e = graph.edges.get(p.edges[j])
                        return (
                          <span key={k} className="inline-flex items-center gap-1.5">
                            <EntityChip type={graph.nodes.get(k)?.type ?? ''}>{shortLabel(graph.nodes.get(k)!)}</EntityChip>
                            {e && (
                              <span className={`font-mono ${e.inferred ? 'text-amber-700' : 'text-ink-500'}`}>
                                {e.source === k ? '—' : '←'}
                                {e.predicate}
                                {e.source === k ? '→' : '—'}
                              </span>
                            )}
                          </span>
                        )
                      })}
                    </span>
                    <span className="mt-1 flex items-center gap-2 text-xs text-ink-500">
                      <InferredBadge inferred={!p.all_direct} /> strength {p.strength.toPrecision(3)}
                    </span>
                  </button>
                </li>
              ))}
            </ol>
            <p className="mt-3 text-xs text-ink-500">
              Strength multiplies link confidences and association scores along the path; direct paths rank first. A path shows
              that records connect, not that one entity affects the other.
            </p>
          </Card>
        )}
      </div>
      <aside className="space-y-4 lg:col-span-2 xl:col-span-1" aria-label="Details">
        <Card title="Details">
          {selNode ? (
            <NodePanel
              node={selNode}
              connections={connectionsOf(graph, selNode.key, labelOf)}
              onEdge={(id) => setSelection({ kind: 'edge', id })}
              actions={[
                { label: 'Explore neighbourhood', onClick: () => patch({ view: null, node: selNode.key }) },
                ...(selNode.type === 'trial' ? [{ label: 'Trial page', to: `/trials/${selNode.key.slice(6)}` }] : []),
              ]}
            />
          ) : selEdge ? (
            <EdgePanel edge={selEdge} labelOf={labelOf} />
          ) : (
            <p className="text-sm text-ink-500">
              Select a node or an edge. Endpoints: <EntityChip type={from.split(':')[0]}>{labelOf(from)}</EntityChip> and{' '}
              <EntityChip type={to.split(':')[0]}>{labelOf(to)}</EntityChip>
            </p>
          )}
        </Card>
      </aside>
    </>
  )
}
