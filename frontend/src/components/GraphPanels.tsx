import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useEntity } from '../api/hooks'
import type { GraphEdgeOut, GraphNodeOut } from '../api/schema'
import { fmtConfidence, fmtInt, humanize, phaseLabel } from '../lib/format'
import { describeEdge, NODE_TYPE_KEYS, NODE_TYPES, nodeTypeMeta, PREDICATES } from '../lib/graph'
import { ExternalLink, InferredBadge, TypeDot } from './ui'

export function NodePanel({
  node,
  actions,
  connections = [],
  onEdge,
}: {
  node: GraphNodeOut
  actions: { label: string; onClick?: () => void; to?: string }[]
  /** edges of this node that are on the canvas, as text (keyboard and screen-reader access) */
  connections?: { id: number; text: string; inferred: boolean }[]
  onEdge?: (id: number) => void
}) {
  const a = node.attributes as Record<string, unknown>
  const entity = useEntity(['disease', 'drug', 'target'].includes(node.type) ? node.key : null)
  const facts: [string, ReactNode][] = []
  if (node.type === 'trial') {
    if (Array.isArray(a.phases) && a.phases.length) facts.push(['Phase', (a.phases as string[]).map(phaseLabel).join(' / ')])
    if (a.overall_status) facts.push(['Status', humanize(String(a.overall_status))])
    if (a.start_year) facts.push(['Start', String(a.start_year)])
    if (a.enrollment != null) facts.push(['Enrollment', fmtInt(Number(a.enrollment))])
  }
  if (a.drug_type) facts.push(['Drug type', String(a.drug_type)])
  if (a.maximum_clinical_stage) facts.push(['Max clinical stage', humanize(String(a.maximum_clinical_stage))])
  if (a.biotype) facts.push(['Biotype', humanize(String(a.biotype))])
  if (Array.isArray(a.therapeutic_areas) && a.therapeutic_areas.length)
    facts.push(['Therapeutic areas', (a.therapeutic_areas as string[]).join(', ')])
  if (a.source_release) facts.push(['Source release', `${a.source} ${a.source_release}`])
  facts.push(['Connections', `${fmtInt(node.degree)} direct${node.degree_all > node.degree ? `, ${fmtInt(node.degree_all - node.degree)} inferred` : ''}`])

  return (
    <div className="space-y-3 text-sm">
      <div>
        <p className="flex items-center gap-1.5 text-xs text-ink-500">
          <TypeDot type={node.type} />
          {nodeTypeMeta(node.type).label} · <span className="font-mono">{node.key}</span>
        </p>
        <h3 className="mt-1 font-semibold leading-snug text-ink-950">{node.label}</h3>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        {facts.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-ink-500">{k}</dt>
            <dd className="text-ink-900">{v}</dd>
          </div>
        ))}
      </dl>
      {entity.data && (
        <div className="rounded-md bg-ink-50 p-2.5 text-xs text-ink-700">
          {entity.data.description && <p className="mb-1.5 line-clamp-4">{entity.data.description}</p>}
          <p>
            Trials: {Object.entries(entity.data.trial_links).map(([r, n]) => `${fmtInt(n)} as ${humanize(r).toLowerCase()}`).join(', ') || 'none'}
            {' · '}Publications: {fmtInt(entity.data.publication_count)} · Aliases: {fmtInt(entity.data.aliases.length)}
          </p>
        </div>
      )}
      {node.source_url && <ExternalLink href={node.source_url}>Source record</ExternalLink>}
      {connections.length > 0 && (
        <details open={connections.length <= 8}>
          <summary className="cursor-pointer text-xs font-medium text-ink-700">Connections shown ({connections.length})</summary>
          <ul className="mt-1 max-h-48 space-y-0.5 overflow-auto">
            {connections.map((c) => (
              <li key={c.id}>
                <button onClick={() => onEdge?.(c.id)} className="w-full rounded px-1.5 py-0.5 text-left text-xs text-ink-700 hover:bg-ink-50">
                  {c.text} {c.inferred && <span className="text-amber-700">(inferred)</span>}
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      <div className="flex flex-wrap gap-2 pt-1">
        {actions.map((act) =>
          act.to ? (
            <Link key={act.label} to={act.to} className="rounded-md bg-white px-2.5 py-1 text-xs font-medium text-ink-900 ring-1 ring-inset ring-ink-100 hover:bg-ink-50">
              {act.label}
            </Link>
          ) : (
            <button key={act.label} onClick={act.onClick} className="rounded-md bg-white px-2.5 py-1 text-xs font-medium text-ink-900 ring-1 ring-inset ring-ink-100 hover:bg-ink-50">
              {act.label}
            </button>
          ),
        )}
      </div>
    </div>
  )
}

type EvidenceItem = string | { ids?: string[]; urls?: string[]; source?: string }

export function EdgePanel({ edge, labelOf }: { edge: GraphEdgeOut; labelOf: (key: string) => string }) {
  const p = PREDICATES[edge.predicate]
  const prov = edge.provenance
  const details = prov.details as Record<string, unknown>
  const attrs = edge.attributes as Record<string, unknown>
  return (
    <div className="space-y-3 text-sm">
      <div>
        <p className="flex items-center gap-2 text-xs text-ink-500">
          Relationship <InferredBadge inferred={edge.inferred} />
        </p>
        <h3 className="mt-1 font-semibold leading-snug text-ink-950">{describeEdge(edge, labelOf)}</h3>
        {p && <p className="mt-1 text-xs text-ink-500">{p.source}</p>}
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        <dt className="text-ink-500">Confidence</dt>
        <dd className="tabular-nums">{fmtConfidence(edge.confidence)}</dd>
        {edge.weight != null && (
          <>
            <dt className="text-ink-500">{edge.predicate === 'associated_with' ? 'Association score' : edge.predicate === 'investigated_for' ? 'Trials' : 'Weight'}</dt>
            <dd className="tabular-nums">{edge.predicate === 'investigated_for' ? fmtInt(edge.weight) : edge.weight.toFixed(3)}</dd>
          </>
        )}
        <dt className="text-ink-500">Source</dt>
        <dd>
          {prov.source}
          {prov.source_release && ` ${prov.source_release}`}
        </dd>
        {prov.method && (
          <>
            <dt className="text-ink-500">Method</dt>
            <dd className="font-mono text-xs">{prov.method}</dd>
          </>
        )}
        {typeof details.source_value === 'string' && (
          <>
            <dt className="text-ink-500">Registry text</dt>
            <dd className="break-words">
              “{details.source_value}” <span className="text-xs text-ink-500">({String(details.source_field)})</span>
            </dd>
          </>
        )}
        {Array.isArray(attrs.mechanisms) && (
          <>
            <dt className="text-ink-500">Mechanism</dt>
            <dd>{(attrs.mechanisms as string[]).join('; ')}</dd>
          </>
        )}
        {attrs.datasource_scores != null && typeof attrs.datasource_scores === 'object' && (
          <>
            <dt className="text-ink-500">Evidence scores</dt>
            <dd className="text-xs">
              {Object.entries(attrs.datasource_scores as Record<string, number>)
                .map(([k, v]) => `${k} ${v.toFixed(2)}`)
                .join(' · ')}
            </dd>
          </>
        )}
      </dl>
      {edge.inferred && (
        <p className="rounded-md bg-amber-50 p-2.5 text-xs text-amber-900">
          Inferred by TrialGraph, not stated by any source: trials that test this drug also study this disease. It says nothing
          about efficacy.
        </p>
      )}
      <Evidence items={edge.evidence as EvidenceItem[]} />
    </div>
  )
}

function Evidence({ items }: { items: EvidenceItem[] }) {
  if (!items.length) return null
  return (
    <div>
      <p className="mb-1 text-xs font-medium uppercase tracking-wide text-ink-500">Evidence</p>
      <ul className="max-h-56 space-y-1 overflow-auto text-xs">
        {items.map((it, i) =>
          typeof it === 'string' ? (
            <li key={i}>
              {/^NCT\d{8}$/.test(it) ? (
                <Link to={`/trials/${it}`} className="font-mono text-accent-700 hover:underline">
                  {it}
                </Link>
              ) : (
                it
              )}
            </li>
          ) : (
            <li key={i}>
              <span className="text-ink-500">{it.source}: </span>
              {(it.urls ?? []).length
                ? (it.urls ?? []).map((u, j) => (
                    <ExternalLink key={u} href={u} className="mr-2">
                      {it.ids?.[j] ?? u}
                    </ExternalLink>
                  ))
                : (it.ids ?? []).join(', ')}
            </li>
          ),
        )}
      </ul>
    </div>
  )
}

export function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-500">
      {NODE_TYPE_KEYS.map((t) => (
        <span key={t} className="inline-flex items-center gap-1.5">
          <TypeDot type={t} />
          {NODE_TYPES[t].plural}
        </span>
      ))}
      <span className="inline-flex items-center gap-1.5">
        <svg width="22" height="6" aria-hidden>
          <line x1="0" y1="3" x2="22" y2="3" stroke="#a3aec4" strokeWidth="2" />
        </svg>
        direct
      </span>
      <span className="inline-flex items-center gap-1.5">
        <svg width="22" height="6" aria-hidden>
          <line x1="0" y1="3" x2="22" y2="3" stroke="#d97706" strokeWidth="2" strokeDasharray="4 3" />
        </svg>
        inferred
      </span>
    </div>
  )
}
