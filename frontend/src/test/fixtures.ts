/**
 * Synthetic API responses for component tests. Typed against the generated schema, so a
 * backend change that alters a response shape breaks the type check here.
 */
import type {
  GraphEdgeOut,
  GraphNodeOut,
  PathResponse,
  SearchResponse,
  Statistics,
  SubgraphResponse,
  TrialDetail,
  TrialEntitiesResponse,
  TrialSummary,
} from '../api/schema'

export const summary = (nct: string, title: string, extra: Partial<TrialSummary> = {}): TrialSummary => ({
  nct_id: nct,
  brief_title: title,
  overall_status: 'RECRUITING',
  phases: ['PHASE3'],
  study_type: 'INTERVENTIONAL',
  conditions: ['Non-Small Cell Lung Cancer'],
  interventions: [{ intervention_type: 'DRUG', name: 'Pembrolizumab', description: null, other_names: [] }],
  lead_sponsor: 'Test Sponsor',
  start_date: '2024-04-01',
  completion_date: null,
  enrollment_count: 675,
  countries: ['Spain', 'France'],
  has_results: false,
  source_url: `https://clinicaltrials.gov/study/${nct}`,
  ...extra,
})

export const searchResponse: SearchResponse = {
  mode: 'hybrid',
  query: {
    raw: 'Keytruda phase 3 lung cancer',
    text: 'Keytruda lung cancer',
    extracted: [{ kind: 'phase', text: 'phase 3', values: ['PHASE3'] }],
    applied_filters: { phases: ['PHASE3'] },
    entities: [{ key: 'drug:CHEMBL3137343', type: 'drug', name: 'PEMBROLIZUMAB', matched: 'Keytruda', alias_kind: 'trade_name' }],
    entity_coverage: 0.333,
  },
  total: 2,
  total_is_estimate: true,
  page: 1,
  page_size: 20,
  results: [
    {
      rank: 1,
      score: 0.0219,
      trial: summary('NCT00000001', 'Pembrolizumab in advanced lung cancer'),
      explanation: {
        lexical_rank: 2,
        lexical_score: 2.48,
        semantic_rank: 2,
        semantic_similarity: 0.41,
        entity_rank: 1,
        matched_terms: [{ term: 'keytruda', fields: ['conditions/interventions/MeSH'] }],
        entity_matches: ["intervention linked to PEMBROLIZUMAB (query: 'Keytruda', confidence 0.80)"],
        signals: ['found by both lexical and semantic retrieval'],
      },
    },
    {
      rank: 2,
      score: 0.018,
      trial: summary('NCT00000002', 'Chemotherapy in lung cancer', { overall_status: 'TERMINATED' }),
      explanation: {
        lexical_rank: 1,
        lexical_score: 3.1,
        semantic_rank: null,
        semantic_similarity: null,
        entity_rank: null,
        matched_terms: [],
        entity_matches: [],
        signals: [],
      },
    },
  ],
  facets: { pool_size: 2, phase: { PHASE3: 2 }, status: { RECRUITING: 1, TERMINATED: 1 }, study_type: { INTERVENTIONAL: 2 }, country: { Spain: 2, France: 2 } },
  timing_ms: { total: 37.2 },
}

export const trialDetail: TrialDetail = {
  ...summary('NCT00000001', 'Pembrolizumab in advanced lung cancer'),
  official_title: 'A Phase 3 Study of Pembrolizumab',
  acronym: 'KEY-1',
  brief_summary: 'This study evaluates pembrolizumab.',
  detailed_description: null,
  why_stopped: null,
  allocation: 'RANDOMIZED',
  intervention_model: 'PARALLEL',
  primary_purpose: 'TREATMENT',
  masking: 'NONE',
  enrollment_type: 'ESTIMATED',
  primary_completion_date: '2027-01-01',
  first_posted_date: '2024-01-15',
  last_update_posted_date: '2025-06-01',
  dates_raw: {},
  eligibility_criteria: 'Inclusion: adults',
  sex: 'ALL',
  minimum_age: '18 Years',
  maximum_age: null,
  healthy_volunteers: false,
  keywords: [],
  sponsors: [
    { name: 'Test Sponsor', org_class: 'INDUSTRY', role: 'lead' },
    { name: 'Partner Org', org_class: 'OTHER', role: 'collaborator' },
  ],
  mesh_terms: [],
  locations: [{ facility: 'Hospital A', status: null, city: 'Madrid', state: null, country: 'Spain', lat: null, lon: null }],
  location_count: 3,
  outcomes: [],
  references: [{ pmid: 31562799, reference_type: 'RESULT', citation: 'Doe J. A trial report.', url: 'https://pubmed.ncbi.nlm.nih.gov/31562799/' }],
}

export const trialEntities: TrialEntitiesResponse = {
  nct_id: 'NCT00000001',
  items: [
    {
      entity: { key: 'drug:CHEMBL3137343', type: 'drug', canonical_id: 'CHEMBL3137343', name: 'PEMBROLIZUMAB', source_url: null },
      link: { role: 'intervention', method: 'name_unique', confidence: 0.8, source_field: 'interventions.name', source_value: 'Pembrolizumab' },
    },
  ],
}

const node = (key: string, type: string, label: string, degree = 3): GraphNodeOut => ({
  key,
  type,
  label,
  degree,
  degree_all: degree,
  source_url: null,
  attributes: {},
})

const edge = (id: number, source: string, predicate: string, target: string, extra: Partial<GraphEdgeOut> = {}): GraphEdgeOut => ({
  id,
  source,
  target,
  predicate,
  inferred: false,
  confidence: 1,
  weight: null,
  provenance: { source: 'opentargets', source_release: '26.09', method: 'chembl_mechanism', details: {} },
  evidence: [],
  attributes: {},
  ...extra,
})

export const DRUG = 'drug:CHEMBL_A'
export const subgraph: SubgraphResponse = {
  seed: DRUG,
  nodes: [node(DRUG, 'drug', 'DRUGAMAB', 40), node('target:ENSG_1', 'target', 'GENE1'), node('disease:EFO_1', 'disease', 'disease one'), node('trial:NCT00000001', 'trial', 'Pembrolizumab in advanced lung cancer')],
  edges: [
    edge(1, DRUG, 'targets', 'target:ENSG_1', { evidence: [{ source: 'PubMed', ids: ['111'], urls: ['https://europepmc.org/abstract/MED/111'] }] }),
    edge(2, DRUG, 'investigated_for', 'disease:EFO_1', {
      inferred: true,
      confidence: 0.8,
      weight: 1,
      provenance: { source: 'trialgraph', source_release: null, method: 'trial_cooccurrence', details: {} },
      evidence: ['NCT00000001'],
    }),
    edge(3, 'trial:NCT00000001', 'tests', DRUG, { confidence: 0.8, provenance: { source: 'ctgov', source_release: null, method: 'name_unique', details: { source_field: 'interventions.name', source_value: 'Drugamab' } } }),
  ],
  depth_of: { [DRUG]: 0, 'target:ENSG_1': 1, 'disease:EFO_1': 1, 'trial:NCT00000001': 1 },
  limits: { depth: 2, max_nodes: 150, per_node: 25, max_edges: 1000, truncated_nodes: true, truncated_edges: false, capped: { [DRUG]: 40 } },
}

export const pathResponse: PathResponse = {
  source: DRUG,
  target: 'disease:EFO_1',
  found: true,
  reason: 'found',
  length: 2,
  max_depth: 4,
  total_shortest_paths: 1,
  candidates_ranked: 1,
  exhaustive: true,
  explored_edges: 12,
  paths: [{ nodes: [DRUG, 'trial:NCT00000001', 'disease:EFO_1'], edges: [3, 4], all_direct: true, strength: 0.8 }],
  nodes: [subgraph.nodes[0], subgraph.nodes[3], subgraph.nodes[2]],
  edges: [subgraph.edges[2], edge(4, 'trial:NCT00000001', 'studies', 'disease:EFO_1')],
}

export const statistics: Statistics = {
  generated_at: '2026-12-25T18:00:00Z',
  counts: { trials: 4653, entities: 3140, diseases: 1200, drugs: 1119, targets: 821, trial_entity_links: 15768, entity_relations: 34336, publications: 7371, trial_references: 7640, graph_edges: 75806 },
  coverage: { trials: 4653, with_condition_entity: 4284, with_intervention_entity: 2385, with_any_entity: 4505, with_pubmed_reference: 1677, with_stored_publication: 1677, with_results: 835 },
  phase_distribution: [{ key: 'PHASE2', count: 1000, ref: null }, { key: 'NONE', count: 974, ref: null }],
  status_distribution: [{ key: 'COMPLETED', count: 2139, ref: null }],
  study_type_distribution: [{ key: 'INTERVENTIONAL', count: 3679, ref: null }],
  start_year_distribution: [{ key: '1990', count: 2, ref: null }, { key: '2020', count: 300, ref: null }],
  enrollment_distribution: [{ key: '<50', count: 1778, ref: null }],
  top_conditions: [{ key: 'Breast Neoplasms', count: 200, ref: null }],
  top_countries: [{ key: 'United States', count: 1950, ref: null }],
  top_sponsors: [{ key: 'AstraZeneca', count: 77, ref: null }],
  top_drugs: [{ key: 'PEMBROLIZUMAB', count: 345, ref: 'drug:CHEMBL3137343' }],
  top_targets: [{ key: 'PDCD1', count: 466, ref: 'target:ENSG00000188389' }],
  link_methods: [{ key: 'condition · mesh_xref', count: 5985, ref: null }],
  graph_edges: [{ key: 'associated_with', count: 32101, ref: null }, { key: 'investigated_for*', count: 7224, ref: null }],
  sources: [{ key: 'ctgov', name: 'ClinicalTrials.gov', license: 'Public domain. See https://clinicaltrials.gov/about-site/terms-conditions', last_success: '2026-12-25T11:22:29Z', runs: 2 }],
}
