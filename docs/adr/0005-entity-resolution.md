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
   Child molecules (salt forms) collapse to their ChEMBL parent. Drug synonyms that Open
   Targets imports from AACT are ignored: AACT derives them from ClinicalTrials.gov
   intervention text, and in release 26.09 NIVOLUMAB lists "pembrolizumab" and CISPLATIN lists
   "carboplatin" among them. Disease candidates in the "measurement" therapeutic area
   ("multiple sclerosis symptom measurement", "body weight") are traits, not conditions, and
   are never candidates. Normalisation covers case, dashes, dose and route words and
   brackets, plus combination splitting ("A + B"), except for bispecifics and conjugates,
   which are one molecule. There is no similarity-score fuzzy matching. Fuzzy suggestions may
   be offered in the UI later, never stored as links.
3. **Ambiguity is not guessed.** Several candidate entities, or a drug's names disagreeing
   on the molecule, leave the input unresolved. Each decision and the most frequent
   unresolved inputs are kept in the run's stats and in the quality report.
4. **Gene mentions need specificity or corroboration.** Upper-case symbol-shaped tokens in
   titles and keywords must equal an approved symbol or symbol synonym of exactly one target
   and must not be on a stop list of clinical abbreviations (AD, MS, CT, TNBC, …). That alone
   was not enough. A manual audit found 7 of 25 sampled mentions wrong, all letters-only
   tokens (LAR, CPAP, FOR, DDR, BET, IMPACT, ABCP). So:
   - A token with a digit is accepted: `symbol_exact` (0.6) if it is the approved symbol,
     `symbol_synonym` (0.5) if it is a synonym with at least two letters (HER2, PD-L1, IL-6;
     not A14 or Q10).
   - *Amended 2026-12-26 (enrichment run 14, audit 4):* at full scale, synonyms with a digit
     collided with product codes and trial acronyms (CT120, CISS2; audit 3, 21/25).
     - A hyphenated spelling of the approved symbol (IL-2) counts as the approved symbol.
     - Any other synonym is provisional. It becomes `symbol_synonym` only when a linked drug's
       ChEMBL mechanism confirms the same synonym → target mapping (hyphens ignored) in at
       least 2 trials; otherwise it is dropped.
     - Audit 4 measured kept synonyms at 47/50. About 1,050 correct links are lost (CD8,
       PD-L2, NKG2D), which is accepted for now and recorded in DEVELOPMENT.md.
   - Any mention is upgraded to `symbol_corroborated` (0.75) if the same trial links a drug
     whose ChEMBL mechanism targets that gene, or if the token is the approved symbol and the
     gene has a stored association with one of the trial's conditions.
   - A letters-only token with no such corroboration is dropped. Mere association with a
     broad condition is not enough for a synonym: it let FOR→WWOX and BET→DNER through.
5. **Every link carries its method and confidence** (mesh_xref 1.0 … symbol_synonym 0.5), the
   source field and the exact string that was resolved, so the graph and the UI can show it
   and filter by confidence.
6. **Only what trials need is stored.** Entities are those linked from trials, plus the
   mechanism-of-action targets of linked drugs. Every run prunes entities that no longer meet
   this, including ones left by earlier runs. Relations are source-asserted only:
   ChEMBL mechanisms (drug `targets` target) and Open Targets direct association scores
   (target `associated_with` disease) restricted to diseases linked to trials.
7. **Associations need independent evidence.** An association is stored only if at least one
   datasource is something other than literature text mining (`europepmc`) or
   `clinical_precedence`, which is derived partly from trial records. In the first full run,
   111,205 of 183,957 returned associations were text-mining only. Storing them would have
   inflated the graph with co-mentions.

## Consequences

- Recall is deliberately traded for precision. Unresolved inputs are visible, not hidden.
- Precision is measured by manual audit of seeded random samples per method
  (`benchmarks/audit_links.py`, results in `docs/ENTITY_LINK_AUDIT.md`), not assumed from the
  rules.
- Open Targets association scores include a `clinical_precedence` component derived partly
  from trial records, so they are not independent of TrialGraph's own source. Per-datasource
  scores are stored so the graph can exclude that component.
- Measured (run 9, 4,653 trials): 1,200 diseases, 1,119 drugs and 821 targets.
  9,578 condition, 5,026 intervention and 1,164 gene-mention links. 2,235 mechanism and
  32,101 association relations; 149,395 associations were dropped under point 7.
  4,505 of 4,653 trials have at least one link. Audit results are in
  `docs/ENTITY_LINK_AUDIT.md`.
- The resolver cache is keyed by Open Targets release: a new release re-resolves terms.
- The GraphQL API is appropriate at this size. The 50k-trial build (M9) should use the release
  Parquet files for the same rules.
