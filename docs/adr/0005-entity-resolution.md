# ADR 0005 — Identifier-first entity resolution, exact matches only

Status: accepted (2026-12-25)

## Context

Trials name conditions, drugs and genes in free text ("Pembrolizumab 200 mg IV",
"Pancreatic Cancer"), and ClinicalTrials.gov adds MeSH descriptors to many of them. To build
a knowledge graph, these must become entities with stable identifiers, without inventing
associations. A wrong link (pembrolizumab linked to the wrong molecule, "AD" to a gene) is
worse than a missing one, because the graph will propagate it.

## Decision

1. **Identifiers first.** A condition with a MeSH descriptor is resolved to the Open Targets
   disease whose `dbXRefs` contain that MeSH id, even if its name matched several diseases.
   If none can be confirmed, the entity is keyed by the MeSH id itself (`MESH:D…`), which is
   still an authoritative NLM identifier. Free text alone never creates an entity.
2. **Exact matches only, verified locally.** Open Targets `mapIds` supplies *candidates*. It is
   search-backed and returns related entities too ("Pembrolizumab" → nivolumab, toripalimab,
   pembrolizumab). A candidate is accepted only if the normalised query equals one of the
   entity's own names, exact synonyms, trade names or symbols in its Open Targets record.
   Child molecules (salt forms) collapse to their ChEMBL parent. Normalisation covers case,
   dashes, dose and route words and brackets, plus combination splitting ("A + B"). There is
   no similarity-score fuzzy matching. Fuzzy suggestions may be offered in the UI later, never
   stored as links.
3. **Ambiguity is not guessed.** Several candidate entities, or a drug's names disagreeing
   on the molecule, leave the input unresolved. Each decision and the most frequent
   unresolved inputs are kept in the run's stats and in the quality report.
4. **Gene mentions are guarded.** Upper-case symbol-shaped tokens in titles and keywords are
   accepted only if they equal an approved symbol or symbol synonym of exactly one target and
   are not on a stop list of clinical abbreviations (AD, MS, CT, TNBC, …).
5. **Every link carries its method and confidence** (mesh_xref 1.0 … symbol_exact 0.6), the
   source field and the exact string that was resolved, so the graph and the UI can show it
   and filter by confidence.
6. **Only what trials need is stored.** Entities are those linked from trials, plus the
   mechanism-of-action targets of linked drugs. Relations are source-asserted only:
   ChEMBL mechanisms (drug `targets` target) and Open Targets direct association scores
   (target `associated_with` disease) restricted to diseases linked to trials.
7. **Associations need independent evidence.** An association is stored only if at least one
   datasource is something other than literature text mining (`europepmc`) or
   `clinical_precedence`, which is derived partly from trial records. In the first full run,
   111,205 of 183,957 returned associations were text-mining only. Storing them would have
   inflated the graph with co-mentions.

## Consequences

- Recall is deliberately traded for precision. Unresolved inputs are visible, not hidden.
- Open Targets association scores include a `clinical_precedence` component derived partly
  from trial records, so they are not independent of TrialGraph's own source. Per-datasource
  scores are stored so the graph can exclude that component.
- The resolver cache is keyed by Open Targets release: a new release re-resolves terms.
- The GraphQL API is appropriate at this size. The 50k-trial build (M9) should use the release
  Parquet files for the same rules.
