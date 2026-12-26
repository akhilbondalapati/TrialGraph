// Generated from the FastAPI OpenAPI schema by `trialgraph api-types`. Do not edit by hand.
// backend/tests/test_api_types.py fails when this file is out of date.

export interface AliasOut {
  alias: string
  kind: string
  source: string | null
}

export interface Bucket {
  key: string
  count: number
  /** graph node key when the bucket is an entity, e.g. drug:CHEMBL… */
  ref: string | null
}

/** How much of the corpus each enrichment reaches (counts of trials). */
export interface Coverage {
  trials: number
  with_condition_entity: number
  with_intervention_entity: number
  with_any_entity: number
  with_pubmed_reference: number
  with_stored_publication: number
  with_results: number
}

export interface EdgeProvenance {
  /** ctgov | pubmed | opentargets | trialgraph (derived) */
  source: string
  source_release: string | null
  /** resolution method or derivation rule */
  method: string | null
  /** source field, source value, ingestion run */
  details: Record<string, unknown>
}

export interface EntityDetail {
  /** graph node key, e.g. drug:CHEMBL3137343 */
  key: string
  type: string
  canonical_id: string
  name: string
  source_url: string | null
  description: string | null
  attributes: Record<string, unknown>
  aliases: AliasOut[]
  xrefs: string[]
  source: SourceOut
  /** linked trials per role */
  trial_links: Record<string, number>
  publication_count: number
  /** source-asserted relations per predicate */
  relation_counts: Record<string, number>
  graph_degree: number
}

export interface EntityLinkOut {
  /** condition | intervention | mentioned_target */
  role: string
  /** how the trial field was resolved (docs/adr/0005) */
  method: string
  confidence: number
  source_field: string
  source_value: string
}

export interface EntityPublication {
  publication: PublicationOut
  mesh_ui: string
  major_topic: boolean
}

export interface EntityPublicationsResponse {
  entity: EntityRef
  total: number
  page: number
  page_size: number
  items: EntityPublication[]
}

export interface EntityRef {
  /** graph node key, e.g. drug:CHEMBL3137343 */
  key: string
  type: string
  canonical_id: string
  name: string
  source_url: string | null
}

export interface EntitySearchHit {
  /** graph node key, e.g. drug:CHEMBL3137343 */
  key: string
  type: string
  canonical_id: string
  name: string
  source_url: string | null
  /** the name, alias or identifier that matched the query */
  matched: string
  /** identifier | name | synonym | trade_name | symbol | ... */
  match_kind: string
  /** exact | prefix | fuzzy */
  match: string
  similarity: number
  trial_count: number
}

export interface EntitySearchResponse {
  query: string
  results: EntitySearchHit[]
}

export interface EntityTrial {
  trial: TrialSummary
  link: EntityLinkOut
}

export interface EntityTrialsResponse {
  entity: EntityRef
  total: number
  page: number
  page_size: number
  items: EntityTrial[]
}

/** Why a result is here. Every signal that contributed is listed. */
export interface Explanation {
  lexical_rank: number | null
  lexical_score: number | null
  semantic_rank: number | null
  semantic_similarity: number | null
  entity_rank: number | null
  matched_terms: MatchedTerm[]
  entity_matches: string[]
  signals: string[]
}

export interface Facets {
  /** facet counts cover this many ranked candidates (the top of the ranking), not necessarily every match */
  pool_size: number
  phase: Record<string, number>
  status: Record<string, number>
  study_type: Record<string, number>
  country: Record<string, number>
}

export interface GraphEdgeOut {
  id: number
  /** node key; edges are stored in their natural direction */
  source: string
  target: string
  predicate: string
  /** true only for edges derived by TrialGraph */
  inferred: boolean
  /** certainty that the link is the right entity */
  confidence: number
  /** association score (associated_with) or trial count (investigated_for) */
  weight: number | null
  provenance: EdgeProvenance
  evidence: unknown[]
  attributes: Record<string, unknown>
}

export interface GraphNodeOut {
  /** type-prefixed id, e.g. drug:CHEMBL3137343 */
  key: string
  type: string
  label: string
  /** number of direct (source-asserted) edges */
  degree: number
  /** edges including inferred ones */
  degree_all: number
  source_url: string | null
  attributes: Record<string, unknown>
}

export interface GraphPath {
  nodes: string[]
  edges: number[]
  /** every edge is asserted by a source record */
  all_direct: boolean
  /** product of edge confidences and Open Targets association scores */
  strength: number
}

export interface GraphStats {
  build_id: number | null
  built_at: string | null
  nodes: Record<string, number>
  edges: Record<string, number>
  inferred_edges: number
  isolated_nodes: Record<string, number>
}

export interface HTTPValidationError {
  detail: ValidationError[]
}

export interface InterpretedConstraint {
  kind: string
  text: string
  values: string[]
}

export interface InterventionOut {
  intervention_type: string
  name: string
  description: string | null
  other_names: string[]
}

export interface LocationOut {
  facility: string | null
  status: string | null
  city: string | null
  state: string | null
  country: string | null
  lat: number | null
  lon: number | null
}

export interface MatchedTerm {
  term: string
  fields: string[]
}

export interface MeshTermOut {
  mesh_id: string
  term: string
  kind: string
  is_ancestor: boolean
}

export interface Neighbour {
  node: GraphNodeOut
  edge: GraphEdgeOut
}

export interface NeighbourGroup {
  predicate: string
  node_type: string
  inferred: boolean
  count: number
}

export interface NeighboursResponse {
  node: GraphNodeOut
  total: number
  offset: number
  limit: number
  /** counts of all matching edges */
  groups: NeighbourGroup[]
  neighbours: Neighbour[]
}

export interface OutcomeOut {
  outcome_type: string
  measure: string
  description: string | null
  time_frame: string | null
}

export interface Page_TrialSummary_ {
  items: TrialSummary[]
  total: number
  page: number
  page_size: number
}

export interface PathResponse {
  source: string
  target: string
  found: boolean
  /** found | no_path_within_max_depth | disconnected | budget_exhausted */
  reason: string
  length: number | null
  max_depth: number
  /** all shortest paths, not only those returned */
  total_shortest_paths: number
  candidates_ranked: number
  /** false if the exploration budget stopped the search early; then a missing path is not evidence that none exists */
  exhaustive: boolean
  explored_edges: number
  paths: GraphPath[]
  nodes: GraphNodeOut[]
  edges: GraphEdgeOut[]
}

export interface PublicationDetail {
  pmid: number
  title: string
  journal: string | null
  pub_year: number | null
  pub_date: string | null
  doi: string | null
  pmcid: string | null
  publication_types: string[]
  source_url: string
  abstract: string | null
  mesh_headings: (Record<string, unknown>)[]
  cited_by_trials: string[]
  entities: EntityRef[]
}

export interface PublicationOut {
  pmid: number
  title: string
  journal: string | null
  pub_year: number | null
  pub_date: string | null
  doi: string | null
  pmcid: string | null
  publication_types: string[]
  source_url: string
}

export interface QueryInterpretation {
  raw: string
  text: string
  extracted: InterpretedConstraint[]
  applied_filters: Record<string, string[] | string | boolean | null>
  /** entities recognized in the query (used for ranking only when entities=true) */
  entities: RecognizedEntity[]
  /** share of the query's topical words the entities account for; scales the entity signal */
  entity_coverage: number | null
}

export interface RecognizedEntity {
  key: string
  type: string
  name: string
  /** the query text that matched an alias */
  matched: string
  alias_kind: string
}

export interface ReferenceOut {
  pmid: number
  reference_type: string | null
  citation: string | null
  url: string
}

export interface SearchResponse {
  mode: 'lexical' | 'semantic' | 'hybrid'
  query: QueryInterpretation
  total: number
  total_is_estimate: boolean
  page: number
  page_size: number
  results: SearchResult[]
  facets: Facets | null
  timing_ms: Record<string, number>
}

export interface SearchResult {
  rank: number
  score: number
  trial: TrialSummary
  explanation: Explanation
}

export interface SourceOut {
  key: string
  name: string
  url: string
  license: string
  release: string | null
}

export interface SourceStatus {
  key: string
  name: string
  license: string | null
  last_success: string | null
  runs: number
}

export interface SponsorOut {
  name: string
  org_class: string | null
  role: string
}

export interface Statistics {
  /** when these aggregates were computed; reused until the database is written to */
  generated_at: string
  counts: Record<string, number>
  coverage: Coverage
  /** registry phase codes joined by '/'; NONE = no phase listed, NA = not applicable */
  phase_distribution: Bucket[]
  status_distribution: Bucket[]
  study_type_distribution: Bucket[]
  start_year_distribution: Bucket[]
  /** actual or anticipated enrollment */
  enrollment_distribution: Bucket[]
  /** registry MeSH condition terms, non-ancestor */
  top_conditions: Bucket[]
  top_countries: Bucket[]
  /** lead sponsors */
  top_sponsors: Bucket[]
  /** distinct trials testing the drug (resolved links) */
  top_drugs: Bucket[]
  /** distinct trials that mention the gene or test a drug that targets it (ChEMBL mechanism); one inference step */
  top_targets: Bucket[]
  /** trial-entity links by role/method */
  link_methods: Bucket[]
  /** graph edges by predicate; key ends in * if inferred */
  graph_edges: Bucket[]
  sources: SourceStatus[]
}

export interface SubgraphLimits {
  depth: number
  max_nodes: number
  per_node: number
  max_edges: number
  /** the node budget was reached */
  truncated_nodes: boolean
  /** the edge budget was reached */
  truncated_edges: boolean
  /** nodes whose matching edges exceeded per_node, with their full count */
  capped: Record<string, number>
}

export interface SubgraphResponse {
  seed: string
  nodes: GraphNodeOut[]
  edges: GraphEdgeOut[]
  depth_of: Record<string, number>
  limits: SubgraphLimits
}

export interface TrialDetail {
  nct_id: string
  brief_title: string
  overall_status: string
  phases: string[]
  study_type: string | null
  conditions: string[]
  interventions: InterventionOut[]
  lead_sponsor: string | null
  start_date: string | null
  completion_date: string | null
  enrollment_count: number | null
  countries: string[]
  has_results: boolean
  official_title: string | null
  acronym: string | null
  brief_summary: string | null
  detailed_description: string | null
  why_stopped: string | null
  allocation: string | null
  intervention_model: string | null
  primary_purpose: string | null
  masking: string | null
  enrollment_type: string | null
  primary_completion_date: string | null
  first_posted_date: string | null
  last_update_posted_date: string | null
  dates_raw: Record<string, unknown>
  eligibility_criteria: string | null
  sex: string | null
  minimum_age: string | null
  maximum_age: string | null
  healthy_volunteers: boolean | null
  keywords: string[]
  sponsors: SponsorOut[]
  mesh_terms: MeshTermOut[]
  locations: LocationOut[]
  location_count: number
  outcomes: OutcomeOut[]
  references: ReferenceOut[]
  source_url: string
}

export interface TrialEntitiesResponse {
  nct_id: string
  items: TrialEntity[]
}

export interface TrialEntity {
  entity: EntityRef
  link: EntityLinkOut
}

export interface TrialSummary {
  nct_id: string
  brief_title: string
  overall_status: string
  phases: string[]
  study_type: string | null
  conditions: string[]
  interventions: InterventionOut[]
  lead_sponsor: string | null
  start_date: string | null
  completion_date: string | null
  enrollment_count: number | null
  countries: string[]
  has_results: boolean
  source_url: string
}

export interface ValidationError {
  loc: (string | number)[]
  msg: string
  type: string
  input: unknown
  ctx: Record<string, unknown>
}
