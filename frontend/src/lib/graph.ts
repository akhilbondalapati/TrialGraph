/** Graph model helpers shared by the explorer canvas, panels and tests. */
import type { GraphEdgeOut, GraphNodeOut } from '../api/schema'
import { truncate } from './format'

export type NodeType = 'trial' | 'disease' | 'drug' | 'target' | 'publication'

/**
 * Node identity: colour AND shape. The five colours are slots of the dataviz reference
 * palette, validated all-pairs on the white surface (worst CVD ΔE 8.3, normal vision 17.2);
 * aqua and amber are under 3:1 contrast, so every node also carries a text label and a
 * shape, and the explorer lists all nodes as text. Mirrors the --color-ent-* tokens.
 */
export const NODE_TYPES: Record<NodeType, { label: string; plural: string; color: string; shape: string }> = {
  trial: { label: 'Trial', plural: 'Trials', color: '#257de0', shape: 'round-rectangle' },
  disease: { label: 'Disease', plural: 'Diseases', color: '#ec4647', shape: 'ellipse' },
  drug: { label: 'Drug', plural: 'Drugs', color: '#008a17', shape: 'diamond' },
  target: { label: 'Gene / target', plural: 'Genes / targets', color: '#00b894', shape: 'hexagon' },
  publication: { label: 'Publication', plural: 'Publications', color: '#f2a600', shape: 'triangle' },
}

export const NODE_TYPE_KEYS = Object.keys(NODE_TYPES) as NodeType[]

export function nodeTypeMeta(type: string) {
  return NODE_TYPES[type as NodeType] ?? { label: type, plural: type, color: '#475569', shape: 'ellipse' }
}

/** What each predicate asserts, and where the assertion comes from (ADR 0006). */
export const PREDICATES: Record<string, { label: string; source: string; inferred?: boolean }> = {
  studies: { label: 'studies', source: 'ClinicalTrials.gov condition, resolved to a disease' },
  tests: { label: 'tests', source: 'ClinicalTrials.gov intervention, resolved to a drug' },
  mentions: { label: 'mentions', source: 'gene symbol in the trial record' },
  cites: { label: 'cites', source: 'PubMed reference listed in the registry record' },
  about: { label: 'is about', source: 'MeSH heading of the PubMed record' },
  targets: { label: 'targets', source: 'ChEMBL mechanism of action (via Open Targets)' },
  associated_with: { label: 'is associated with', source: 'Open Targets target–disease association' },
  investigated_for: {
    label: 'investigated for',
    source: 'derived by TrialGraph: a trial tests the drug and studies the disease',
    inferred: true,
  },
}

export const PREDICATE_KEYS = Object.keys(PREDICATES)

export function parseNodeKey(key: string): { type: string; id: string } | null {
  const i = key.indexOf(':')
  if (i <= 0) return null
  return { type: key.slice(0, i), id: key.slice(i + 1) }
}

/**
 * Turn what the user typed into a node key when it is unambiguous: NCT ids, PMIDs and
 * already-typed keys. Everything else goes through entity search.
 */
export function directNodeKey(input: string): string | null {
  const s = input.trim()
  if (/^NCT\d{8}$/i.test(s)) return `trial:${s.toUpperCase()}`
  if (/^(PMID:?\s*)?\d{4,9}$/i.test(s)) return `publication:${s.replace(/\D/g, '')}`
  const k = parseNodeKey(s)
  if (k && k.type in NODE_TYPES && k.id) return k.type === 'trial' ? `trial:${k.id.toUpperCase()}` : s
  return null
}

/** Canvas label: trials by NCT id (titles are long), entities by name. */
export function shortLabel(n: GraphNodeOut): string {
  if (n.type === 'trial') return parseNodeKey(n.key)?.id ?? n.key
  if (n.type === 'publication') return `PMID ${parseNodeKey(n.key)?.id ?? ''}`
  return truncate(n.label, 26)
}

export function describeEdge(e: GraphEdgeOut, labelOf: (key: string) => string): string {
  const p = PREDICATES[e.predicate]?.label ?? e.predicate.replaceAll('_', ' ')
  return `${labelOf(e.source)} ${p} ${labelOf(e.target)}`
}

export interface GraphData {
  nodes: Map<string, GraphNodeOut>
  edges: Map<number, GraphEdgeOut>
  /** hop distance from the seed (or path source); drives the concentric layout */
  depth: Map<string, number>
}

export function emptyGraph(): GraphData {
  return { nodes: new Map(), edges: new Map(), depth: new Map() }
}

export function fromResponse(
  nodes: GraphNodeOut[],
  edges: GraphEdgeOut[],
  depthOf: Record<string, number> = {},
): GraphData {
  const g = emptyGraph()
  nodes.forEach((n) => g.nodes.set(n.key, n))
  edges.forEach((e) => g.edges.set(e.id, e))
  Object.entries(depthOf).forEach(([k, d]) => g.depth.set(k, d))
  return g
}

/**
 * Merge an expansion around `around` into `base`. Existing nodes keep their depth; new
 * ones are placed one ring further out than the node they were reached from.
 */
export function mergeGraph(base: GraphData, extra: GraphData, around: string): GraphData {
  const out: GraphData = {
    nodes: new Map(base.nodes),
    edges: new Map(base.edges),
    depth: new Map(base.depth),
  }
  const d0 = base.depth.get(around) ?? 0
  extra.nodes.forEach((n, k) => {
    if (!out.nodes.has(k)) {
      out.nodes.set(k, n)
      out.depth.set(k, d0 + (extra.depth.get(k) ?? 1))
    }
  })
  extra.edges.forEach((e, id) => out.edges.set(id, e))
  return out
}

export interface PathHighlight {
  nodes: Set<string>
  edges: Set<number>
}

export function pathHighlight(path: { nodes: string[]; edges: number[] } | undefined): PathHighlight {
  return { nodes: new Set(path?.nodes ?? []), edges: new Set(path?.edges ?? []) }
}

/** Cytoscape element definitions (kept free of the cytoscape import so it is testable). */
export function toElements(g: GraphData, seed?: string) {
  const maxDepth = Math.max(0, ...g.depth.values())
  const nodes = [...g.nodes.values()].map((n) => ({
    group: 'nodes' as const,
    data: {
      id: n.key,
      label: shortLabel(n),
      type: n.type,
      color: nodeTypeMeta(n.type).color,
      shape: nodeTypeMeta(n.type).shape,
      size: Math.round(18 + 6 * Math.log10(1 + n.degree_all)),
      ring: maxDepth - (g.depth.get(n.key) ?? maxDepth),
      seed: n.key === seed ? 1 : 0,
    },
  }))
  const edges = [...g.edges.values()]
    .filter((e) => g.nodes.has(e.source) && g.nodes.has(e.target))
    .map((e) => ({
      group: 'edges' as const,
      data: {
        id: `e${e.id}`,
        source: e.source,
        target: e.target,
        label: PREDICATES[e.predicate]?.label ?? e.predicate,
        inferred: e.inferred ? 1 : 0,
        width: 1 + 2 * e.confidence,
      },
    }))
  return [...nodes, ...edges]
}

export const PATH_REASONS: Record<string, string> = {
  found: 'Shortest connection found.',
  no_path_within_max_depth: 'No connection within the hop limit. Raise the limit, or include inferred edges.',
  disconnected: 'These nodes are in separate parts of the graph: no connection exists at any length.',
  budget_exhausted: 'The search stopped at its exploration budget before finding a connection; the answer is not exhaustive.',
}
