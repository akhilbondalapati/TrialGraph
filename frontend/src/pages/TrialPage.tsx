import type { ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useTrial, useTrialEntities } from '../api/hooks'
import type { TrialDetail, TrialEntity } from '../api/schema'
import { Card, EntityChip, ErrorState, ExternalLink, PhaseBadges, Spinner, StatusBadge } from '../components/ui'
import { fmtConfidence, fmtDate, fmtInt, humanize } from '../lib/format'
import { nodeTypeMeta } from '../lib/graph'
import { useDocumentTitle } from '../lib/useDocumentTitle'

export function TrialPage() {
  const { nctId = '' } = useParams()
  const id = nctId.toUpperCase()
  const trial = useTrial(id)
  const navigate = useNavigate()
  useDocumentTitle(trial.data ? `${id}: ${trial.data.brief_title}` : id)
  return (
    <div className="mx-auto max-w-7xl px-6 py-6">
      <button
        onClick={() => (window.history.length > 1 ? navigate(-1) : navigate('/'))}
        className="text-sm text-accent-700 hover:underline"
      >
        ← Back
      </button>
      {trial.isError ? (
        <div className="mt-4">
          <ErrorState error={trial.error} onRetry={() => trial.refetch()} />
        </div>
      ) : !trial.data ? (
        <Spinner />
      ) : (
        <TrialView t={trial.data} />
      )}
    </div>
  )
}

function TrialView({ t }: { t: TrialDetail }) {
  const graphHref = `/graph?node=${encodeURIComponent(`trial:${t.nct_id}`)}`
  return (
    <article className="mt-3">
      <header>
        <div className="flex flex-wrap items-center gap-2 text-xs text-ink-500">
          <span className="font-mono text-sm">{t.nct_id}</span>
          {t.acronym && <span>· {t.acronym}</span>}
          <StatusBadge status={t.overall_status} />
          <PhaseBadges phases={t.phases} />
          {t.study_type && <span className="rounded bg-white px-1.5 py-0.5 ring-1 ring-inset ring-ink-100">{humanize(t.study_type)}</span>}
        </div>
        <h1 className="mt-2 text-2xl font-semibold leading-tight tracking-tight text-ink-950">{t.brief_title}</h1>
        {t.official_title && t.official_title !== t.brief_title && <p className="mt-1 text-sm text-ink-500">{t.official_title}</p>}
        <div className="mt-3 flex flex-wrap gap-3 text-sm">
          <ExternalLink href={t.source_url}>View on ClinicalTrials.gov</ExternalLink>
          <Link to={graphHref} className="text-accent-700 hover:underline">
            Open in graph explorer
          </Link>
        </div>
        {t.why_stopped && (
          <p className="mt-3 rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
            <span className="font-medium">Why stopped:</span> {t.why_stopped}
          </p>
        )}
      </header>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="min-w-0 space-y-6">
          {t.brief_summary && (
            <Card title="Summary">
              <Prose text={t.brief_summary} />
              {t.detailed_description && (
                <details className="mt-3">
                  <summary className="cursor-pointer text-sm font-medium text-accent-700">Detailed description</summary>
                  <div className="mt-2">
                    <Prose text={t.detailed_description} />
                  </div>
                </details>
              )}
            </Card>
          )}
          <LinkedEntities nctId={t.nct_id} />
          <Card title="Interventions">
            {t.interventions.length === 0 ? (
              <p className="text-sm text-ink-500">None listed.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {t.interventions.map((iv, i) => (
                  <li key={i}>
                    <span className="font-medium text-ink-900">{iv.name}</span>{' '}
                    <span className="text-xs text-ink-500">{humanize(iv.intervention_type)}</span>
                    {iv.other_names.length > 0 && <span className="text-xs text-ink-500"> · also {iv.other_names.join(', ')}</span>}
                    {iv.description && <p className="mt-0.5 text-ink-700">{iv.description}</p>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
          {t.outcomes.length > 0 && (
            <Card title="Outcome measures">
              <ul className="space-y-3 text-sm">
                {t.outcomes.map((o, i) => (
                  <li key={i}>
                    <span className="mr-2 rounded bg-ink-50 px-1.5 py-0.5 text-xs text-ink-500 ring-1 ring-inset ring-ink-100">{humanize(o.outcome_type)}</span>
                    <span className="text-ink-900">{o.measure}</span>
                    {o.time_frame && <span className="text-xs text-ink-500"> · {o.time_frame}</span>}
                  </li>
                ))}
              </ul>
            </Card>
          )}
          {t.eligibility_criteria && (
            <Card title="Eligibility criteria">
              <dl className="mb-3 flex flex-wrap gap-x-6 gap-y-1 text-sm">
                <Fact label="Sex">{t.sex ? humanize(t.sex) : '–'}</Fact>
                <Fact label="Ages">
                  {t.minimum_age ?? 'none'} to {t.maximum_age ?? 'none'}
                </Fact>
                <Fact label="Healthy volunteers">{t.healthy_volunteers == null ? '–' : t.healthy_volunteers ? 'Accepted' : 'No'}</Fact>
              </dl>
              <details>
                <summary className="cursor-pointer text-sm font-medium text-accent-700">Show criteria as registered</summary>
                <pre className="mt-2 whitespace-pre-wrap font-sans text-sm text-ink-700">{t.eligibility_criteria}</pre>
              </details>
            </Card>
          )}
          <References t={t} />
        </div>

        <aside className="space-y-6">
          <Card title="Key facts">
            <dl className="space-y-2 text-sm">
              <Fact label="Sponsor">{t.lead_sponsor ?? '–'}</Fact>
              {t.sponsors.filter((s) => s.role === 'collaborator').length > 0 && (
                <Fact label="Collaborators">{t.sponsors.filter((s) => s.role === 'collaborator').map((s) => s.name).join('; ')}</Fact>
              )}
              <Fact label="Enrollment">
                {fmtInt(t.enrollment_count)} {t.enrollment_type && <span className="text-ink-500">({humanize(t.enrollment_type)})</span>}
              </Fact>
              <Fact label="Start">{fmtDate(t.start_date)}</Fact>
              <Fact label="Primary completion">{fmtDate(t.primary_completion_date)}</Fact>
              <Fact label="Completion">{fmtDate(t.completion_date)}</Fact>
              <Fact label="First posted">{fmtDate(t.first_posted_date)}</Fact>
              <Fact label="Last update">{fmtDate(t.last_update_posted_date)}</Fact>
              <Fact label="Results posted">{t.has_results ? 'Yes' : 'No'}</Fact>
            </dl>
          </Card>
          <Card title="Design">
            <dl className="space-y-2 text-sm">
              <Fact label="Purpose">{t.primary_purpose ? humanize(t.primary_purpose) : '–'}</Fact>
              <Fact label="Allocation">{t.allocation ? humanize(t.allocation) : '–'}</Fact>
              <Fact label="Model">{t.intervention_model ? humanize(t.intervention_model) : '–'}</Fact>
              <Fact label="Masking">{t.masking ? humanize(t.masking) : '–'}</Fact>
            </dl>
          </Card>
          <Card title="Conditions">
            <ul className="flex flex-wrap gap-1.5 text-sm">
              {t.conditions.map((c) => (
                <li key={c} className="rounded bg-ink-50 px-2 py-0.5 ring-1 ring-inset ring-ink-100">
                  {c}
                </li>
              ))}
            </ul>
            {t.keywords.length > 0 && <p className="mt-3 text-xs text-ink-500">Keywords: {t.keywords.join(', ')}</p>}
          </Card>
          <Card title={`Locations (${fmtInt(t.location_count)})`}>
            {t.countries.length > 0 && <p className="mb-2 text-sm text-ink-700">{t.countries.join(', ')}</p>}
            {/* focusable so keyboard users can scroll a long list */}
            <ul tabIndex={0} aria-label="Trial sites" className="max-h-64 space-y-1 overflow-auto text-xs text-ink-700">
              {t.locations.map((l, i) => (
                <li key={i}>
                  {l.facility ?? 'Unnamed site'}
                  <span className="text-ink-500"> · {[l.city, l.state, l.country].filter(Boolean).join(', ')}</span>
                </li>
              ))}
            </ul>
            {t.locations.length < t.location_count && (
              <p className="mt-2 text-xs text-ink-500">
                Showing {t.locations.length} of {fmtInt(t.location_count)} sites.
              </p>
            )}
          </Card>
        </aside>
      </div>
    </article>
  )
}

function LinkedEntities({ nctId }: { nctId: string }) {
  const q = useTrialEntities(nctId)
  return (
    <Card title="Linked entities">
      <p className="mb-3 text-xs text-ink-500">
        Registry conditions, interventions and gene mentions resolved to Open Targets and MeSH entities. Each link shows the
        registry text it came from, the resolution method and its confidence.
      </p>
      {q.isError ? (
        <ErrorState error={q.error} />
      ) : !q.data ? (
        <Spinner />
      ) : q.data.items.length === 0 ? (
        <p className="text-sm text-ink-500">No entity could be resolved for this trial.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-ink-500">
              <tr>
                <th className="py-1 pr-3 font-medium">Entity</th>
                <th className="py-1 pr-3 font-medium">Role</th>
                <th className="py-1 pr-3 font-medium">From registry text</th>
                <th className="py-1 pr-3 font-medium">Method</th>
                <th className="py-1 text-right font-medium">Confidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100">
              {q.data.items.map((it: TrialEntity, i) => (
                <tr key={i}>
                  <td className="py-1.5 pr-3">
                    <Link to={`/graph?node=${encodeURIComponent(it.entity.key)}`} title={`${nodeTypeMeta(it.entity.type).label}: open in graph explorer`}>
                      <EntityChip type={it.entity.type}>{it.entity.name}</EntityChip>
                    </Link>
                  </td>
                  <td className="py-1.5 pr-3 text-ink-700">{humanize(it.link.role)}</td>
                  <td className="max-w-44 truncate py-1.5 pr-3 text-ink-700" title={it.link.source_value}>
                    {it.link.source_value}
                  </td>
                  <td className="py-1.5 pr-3 font-mono text-xs text-ink-500">{it.link.method}</td>
                  <td className="py-1.5 text-right tabular-nums">{fmtConfidence(it.link.confidence)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

function References({ t }: { t: TrialDetail }) {
  if (!t.references.length) return null
  return (
    <Card title={`Publications (${t.references.length})`}>
      <ul className="space-y-2 text-sm">
        {t.references.map((r) => (
          <li key={r.pmid}>
            {r.citation ? <span className="text-ink-700">{r.citation}</span> : <span className="text-ink-500">No citation text in the registry.</span>}{' '}
            <ExternalLink href={r.url} className="text-xs">
              PMID {r.pmid}
            </ExternalLink>
            {r.reference_type && <span className="ml-2 text-xs text-ink-500">{humanize(r.reference_type)}</span>}
          </li>
        ))}
      </ul>
    </Card>
  )
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-ink-500">{label}</dt>
      <dd className="text-ink-900">{children}</dd>
    </div>
  )
}

function Prose({ text }: { text: string }) {
  return (
    <div className="space-y-2 text-sm leading-relaxed text-ink-700">
      {text.split(/\n\s*\n/).map((p, i) => (
        <p key={i} className="whitespace-pre-line">
          {p.trim()}
        </p>
      ))}
    </div>
  )
}
