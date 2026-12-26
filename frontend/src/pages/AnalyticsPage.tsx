import { Link, useNavigate } from 'react-router-dom'
import { useGraphStats, useStatistics } from '../api/hooks'
import type { Bucket, Statistics } from '../api/schema'
import { ChartCard, type Datum, HBars, INFERRED, Meter, SERIES, StatTile, VBars } from '../components/charts'
import { ErrorState, ExternalLink, Spinner, TypeDot } from '../components/ui'
import { fmtDateTime, fmtInt, humanize, phaseLabel } from '../lib/format'
import { PREDICATES } from '../lib/graph'
import { useDocumentTitle } from '../lib/useDocumentTitle'

const toData = (b: Bucket[], label: (k: string) => string = (k) => k): Datum[] =>
  b.map((x) => ({ key: label(x.key), count: x.count, href: x.ref ? `/graph?node=${encodeURIComponent(x.ref)}` : undefined }))

export function AnalyticsPage() {
  useDocumentTitle('Corpus analytics')
  const stats = useStatistics()
  return (
    <div className="mx-auto max-w-7xl px-6 py-6">
      <h1 className="text-lg font-semibold text-ink-950">Corpus analytics</h1>
      <p className="mt-1 max-w-3xl text-sm text-ink-500">
        Aggregates over the loaded corpus: what is in it, how much of it the enrichment reaches, and where each source
        stands. These describe the data TrialGraph holds, not the whole registry.
        {stats.data && <> Computed {fmtDateTime(stats.data.generated_at)}; recomputed after the data changes.</>}
      </p>
      <div className="mt-5">
        {stats.isError ? <ErrorState error={stats.error} onRetry={() => stats.refetch()} /> : !stats.data ? <Spinner /> : <Dashboard s={stats.data} />}
      </div>
    </div>
  )
}

function Dashboard({ s }: { s: Statistics }) {
  const navigate = useNavigate()
  const graph = useGraphStats()
  const c = s.counts
  const cov = s.coverage
  const pick = (d: Datum) => d.href && navigate(d.href)
  const entityKey = (type: string) => (d: Datum) =>
    d.href ? (
      <Link to={d.href} className="inline-flex items-center gap-1.5 text-accent-700 hover:underline">
        <TypeDot type={type} />
        {d.key}
      </Link>
    ) : (
      d.key
    )
  const direct = s.graph_edges.filter((b) => !b.key.endsWith('*')).reduce((n, b) => n + b.count, 0)
  const inferred = s.graph_edges.filter((b) => b.key.endsWith('*')).reduce((n, b) => n + b.count, 0)
  const edgeData: Datum[] = s.graph_edges.map((b) => {
    const inferred = b.key.endsWith('*')
    const p = b.key.replace(/\*$/, '')
    return { key: `${p}${inferred ? ' (inferred)' : ''}`, count: b.count, color: inferred ? INFERRED : SERIES }
  })
  const recentYears = s.start_year_distribution.filter((b) => Number(b.key) >= 1995)
  const olderYears = s.start_year_distribution.filter((b) => Number(b.key) < 1995).reduce((n, b) => n + b.count, 0)

  return (
    <div className="space-y-6">
      <section aria-label="Totals" className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatTile label="Trials" value={c.trials} />
        <StatTile label="Entities" value={c.entities} hint={`${fmtInt(c.diseases)} diseases · ${fmtInt(c.drugs)} drugs · ${fmtInt(c.targets)} genes`} />
        <StatTile label="Trial–entity links" value={c.trial_entity_links} />
        <StatTile label="Entity relations" value={c.entity_relations} hint="drug targets, target–disease" />
        <StatTile label="Publications" value={c.publications} hint={`${fmtInt(c.trial_references)} registry references`} />
        <StatTile label="Graph edges" value={c.graph_edges} hint={`${fmtInt(direct)} direct · ${fmtInt(inferred)} inferred`} />
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-ink-100 bg-white p-4">
          <h2 className="text-sm font-semibold text-ink-950">Enrichment coverage</h2>
          <p className="mt-0.5 text-xs text-ink-500">Share of {fmtInt(cov.trials)} trials each enrichment reaches.</p>
          <div className="mt-4 space-y-3">
            <Meter label="Any linked entity" part={cov.with_any_entity} whole={cov.trials} />
            <Meter label="Condition resolved to a disease" part={cov.with_condition_entity} whole={cov.trials} />
            <Meter
              label="Intervention resolved to a drug"
              part={cov.with_intervention_entity}
              whole={cov.trials}
              hint="Behavioural, device and procedure interventions have no drug to resolve to."
            />
            <Meter label="Cites a PubMed record" part={cov.with_pubmed_reference} whole={cov.trials} />
            <Meter label="Cited publication stored" part={cov.with_stored_publication} whole={cov.trials} />
            <Meter label="Results posted to the registry" part={cov.with_results} whole={cov.trials} />
          </div>
        </div>
        <ChartCard
          title="Graph edges by relationship"
          note={
            <>
              <span className="inline-flex items-center gap-1">
                <span className="inline-block size-2 rounded-sm" style={{ background: SERIES }} /> direct (source-asserted)
              </span>{' '}
              <span className="ml-2 inline-flex items-center gap-1">
                <span className="inline-block size-2 rounded-sm" style={{ background: INFERRED }} /> inferred by TrialGraph
              </span>
              {graph.data?.built_at && <span className="ml-2">· built {fmtDateTime(graph.data.built_at)}</span>}
            </>
          }
          data={edgeData}
          keyLabel="Relationship"
          renderKey={(d) => (
            <span title={PREDICATES[d.key.split(' ')[0]]?.source}>
              <span className="font-mono text-xs">{d.key}</span>
            </span>
          )}
        >
          <HBars data={edgeData} unit="edges" labelWidth={180} maxLabel={30} />
        </ChartCard>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <ChartCard title="Phase" data={toData(s.phase_distribution, phaseLabel)} total={c.trials} keyLabel="Phase">
          <HBars data={toData(s.phase_distribution, phaseLabel)} total={c.trials} labelWidth={130} />
        </ChartCard>
        <ChartCard title="Overall status" data={toData(s.status_distribution, humanize)} total={c.trials} keyLabel="Status">
          <HBars data={toData(s.status_distribution, humanize)} total={c.trials} labelWidth={170} />
        </ChartCard>
      </section>

      <section className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <ChartCard
          title="Trials by start year"
          note={`Actual or anticipated start dates as registered, so recent and future years include planned trials.${
            olderYears > 0 ? ` Shown from 1995; ${fmtInt(olderYears)} trials started earlier (in the table).` : ''
          }`}
          data={toData(s.start_year_distribution)}
          total={c.trials}
          keyLabel="Year"
        >
          <VBars data={toData(recentYears)} total={c.trials} />
        </ChartCard>
        <ChartCard title="Enrollment" note="Actual or anticipated participants." data={toData(s.enrollment_distribution)} total={c.trials} keyLabel="Participants">
          <VBars data={toData(s.enrollment_distribution)} total={c.trials} />
        </ChartCard>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <ChartCard title="Most tested drugs" note="Distinct trials with a resolved intervention link. Click a bar to open the drug in the graph." data={toData(s.top_drugs)} keyLabel="Drug" renderKey={entityKey('drug')}>
          <HBars data={toData(s.top_drugs)} onPick={pick} />
        </ChartCard>
        <ChartCard
          title="Most studied genes / targets"
          note="Trials that mention the gene, or test a drug that targets it per ChEMBL (one inference step). Drugs acting on several related genes, such as the tubulins, count for each."
          data={toData(s.top_targets)}
          keyLabel="Gene"
          renderKey={entityKey('target')}
        >
          <HBars data={toData(s.top_targets)} onPick={pick} />
        </ChartCard>
      </section>

      <section className="grid gap-6 lg:grid-cols-3">
        <ChartCard title="Top conditions" note="Registry MeSH condition terms." data={toData(s.top_conditions)} total={c.trials} keyLabel="Condition">
          <HBars data={toData(s.top_conditions)} total={c.trials} labelWidth={150} />
        </ChartCard>
        <ChartCard title="Top countries" note="Trials with at least one site in the country." data={toData(s.top_countries)} total={c.trials} keyLabel="Country">
          <HBars data={toData(s.top_countries)} total={c.trials} labelWidth={120} />
        </ChartCard>
        <ChartCard title="Top lead sponsors" data={toData(s.top_sponsors)} total={c.trials} keyLabel="Sponsor">
          <HBars data={toData(s.top_sponsors)} total={c.trials} labelWidth={150} />
        </ChartCard>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-ink-100 bg-white p-4">
          <h2 className="text-sm font-semibold text-ink-950">How trial–entity links were made</h2>
          <p className="mt-0.5 text-xs text-ink-500">Resolution methods are described in ADR 0005; each link keeps its source text and confidence.</p>
          <table className="mt-3 w-full text-left text-sm">
            <thead className="text-xs text-ink-500">
              <tr>
                <th className="py-1 pr-3 font-medium">Role · method</th>
                <th className="py-1 text-right font-medium">Links</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100">
              {s.link_methods.map((b) => (
                <tr key={b.key}>
                  <td className="py-1 pr-3 font-mono text-xs">{b.key}</td>
                  <td className="py-1 text-right tabular-nums">{fmtInt(b.count)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="rounded-lg border border-ink-100 bg-white p-4">
          <h2 className="text-sm font-semibold text-ink-950">Sources</h2>
          <table className="mt-3 w-full text-left text-sm">
            <thead className="text-xs text-ink-500">
              <tr>
                <th className="py-1 pr-3 font-medium">Source</th>
                <th className="py-1 pr-3 font-medium">Last successful run</th>
                <th className="py-1 text-right font-medium">Runs</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100 align-top">
              {s.sources.map((src) => {
                const url = src.license?.match(/https?:\/\/\S+/)?.[0]
                return (
                  <tr key={src.key}>
                    <td className="py-1.5 pr-3">
                      <p className="text-ink-900">{src.name}</p>
                      {url && (
                        <ExternalLink href={url} className="text-xs">
                          Terms
                        </ExternalLink>
                      )}
                    </td>
                    <td className="py-1.5 pr-3 text-ink-700">{src.last_success ? fmtDateTime(src.last_success) : <span className="text-ink-500">no runs of its own (vocabulary)</span>}</td>
                    <td className="py-1.5 text-right tabular-nums">{src.runs}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
