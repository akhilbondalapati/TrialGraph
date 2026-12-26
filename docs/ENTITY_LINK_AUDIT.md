# Entity link audit

Resolution rules can't measure their own precision, so links are checked by hand on seeded
random samples: 25 links per (role, method), drawn with `benchmarks/audit_links.py`. Each
line shows the trial, the exact string that was resolved, the entity it became, and the
trial title. A link is **correct** if the entity is what the source string refers to. It is
judged on the resolution step only. Where ClinicalTrials.gov's own MeSH indexing is odd (a
depression study indexed under "Communicable Diseases"), reproducing the source faithfully
counts as correct.

Reviewer: Claude (AI-assisted), 2026-12-25. One reviewer and 25 links per method: treat
the intervals as rough. The reviewed samples, with each wrong line marked, are in
`docs/audits/`.

## Audit 1: seed 0.42, run 7 (before the symbol, measurement and split fixes)

| role / method | correct | precision [95% Wilson] | errors |
|---|---:|---|---|
| condition / mesh_xref | 25/25 | 1.00 [0.87, 1.00] | |
| condition / mesh_entity | 25/25 | 1.00 [0.87, 1.00] | |
| condition / mesh_name_unique | 24/25 | 0.96 [0.80, 0.99] | Multiple Sclerosis → "multiple sclerosis symptom measurement" |
| condition / name_unique | 25/25 | 1.00 [0.87, 1.00] | |
| intervention / name_unique | 25/25 | 1.00 [0.87, 1.00] | |
| intervention / name_split_unique | 24/25 | 0.96 [0.80, 0.99] | "PD-L1/CTLA4 BsAb" split; PD-L1 → PD-L1 protein entry |
| mentioned_target / symbol_exact | 18/25 | 0.72 [0.52, 0.86] | LAR, CPAP, FOR, DDR, BET, IMPACT, ABCP |
| **all** | **166/175** | 0.95 [0.91, 0.97] | |

Borderline lines counted correct:
- "Umbilical Cord Issue" → HP "Abnormality of the umbilical cord" and "Chronic Heart Failure" →
  "congestive heart failure": both are exact synonyms in the disease records.
- LYS006 → CHEMBL4852381: rests on a ChEMBL-curated synonym, not independently verified.

The errors led to the fixes in ADR 0005, points 2 and 4: letters-only gene tokens need
corroboration, measurement traits are not conditions, and bispecifics and conjugates are not
split.

## Audit 2: seed 0.73, run 8 (after those fixes; changed methods only)

A new seed was used so that the fixes are not graded on the sample that motivated them.

| role / method | correct | precision [95% Wilson] | errors |
|---|---:|---|---|
| mentioned_target / symbol_corroborated | 25/25 | 1.00 [0.87, 1.00] | |
| mentioned_target / symbol_exact | 25/25 | 1.00 [0.87, 1.00] | |
| mentioned_target / symbol_synonym | 24/25 | 0.96 [0.80, 0.99] | OCP2 → SKP1 (oral contraceptive study) |
| intervention / name_split_unique | 22/25 | 0.88 [0.70, 0.96] | PD-L1 → PD-L1 protein; GM-CSF → regramostim; HSV-tk → nalotimagene carmaleucel |

Borderline lines counted correct:
- PPAR → PPARA: a family name, but the trial's own drug targets PPARA.
- HLX04 → bevacizumab: a biosimilar, linked to its reference molecule.
- GLS-010 → zimberelimab: rests on a ChEMBL synonym.

The three gene-mention methods together: 74/75, 0.99 [0.93, 1.00], up from 18/25.

**After audit 2**, combination parts that equal a known gene symbol or synonym are no longer
resolved as drugs. In run 9 that removed exactly 2 split links, the PD-L1 and GM-CSF errors
above. HSV-tk is not a human gene symbol and remains a known error. This last change was
checked only against the sample that motivated it, so the run 9 precision of
`name_split_unique` has not been measured independently. It covers 100 of 5,026 intervention
links.

## Audit 3: seed 0.19, run 13 (full corpus, M9)

The full-corpus enrichment (188,028 trials; 506,642 links) was audited with a new seed, all
methods. Link counts are from run 13.

| role / method | links | correct | precision [95% Wilson] | errors |
|---|---:|---:|---|---|
| condition / mesh_xref | 151,580 | 25/25 | 1.00 [0.87, 1.00] | |
| condition / mesh_entity | 61,954 | 25/25 | 1.00 [0.87, 1.00] | |
| condition / mesh_name_unique | 37,611 | 25/25 | 1.00 [0.87, 1.00] | |
| condition / name_unique | 4,951 | 25/25 | 1.00 [0.87, 1.00] | |
| intervention / name_unique | 225,190 | 25/25 | 1.00 [0.87, 1.00] | |
| intervention / name_split_unique | 5,430 | 25/25 | 1.00 [0.87, 1.00] | |
| mentioned_target / symbol_corroborated | 10,114 | 24/25 | 0.96 [0.80, 0.99] | PML (primary mediastinal lymphoma) → PML gene |
| mentioned_target / symbol_exact | 4,182 | 25/25 | 1.00 [0.87, 1.00] | |
| mentioned_target / symbol_synonym | 5,630 | 21/25 | 0.84 [0.65, 0.94] | CPG2 (glucarpidase) → SYNE1; CISS2 (trial acronym) → CLCF1; CT120 (CAR-T product code) → TLCD3A; CYP3A (subfamily) → CYP3A4 |
| **all** | | **220/225** | 0.98 [0.95, 0.99] | |

Borderline lines counted correct:
- "EXCRETION" → GO excretion and "Menopause" → GO menopause: the entity is what the string
  names, but it is a biological process, not a disease.
- "Influenza Infection" → "Orthomyxoviridae infectious disease": broader than the source.
- "Parkinson Disease 4" on a favezelimab/pembrolizumab cancer trial reproduces the trial's own
  MeSH indexing.

CYP3A → CYP3A4 was counted wrong to stay conservative: CYP3A names a subfamily.

**Finding.** Gene synonyms that look like codes (letters plus digits) collide with trial
acronyms and product codes much more often at full scale: `symbol_synonym` fell from 24/25
(audit 2, dev corpus) to 21/25. Unlike letters-only tokens, these synonyms are linked without
corroboration. The likely fix is to require corroboration for non-approved synonyms as well.
It is not in M9: it needs a re-run of the 1.6-hour enrichment and a fresh audit. Until then,
about one in six of the 5,630 `symbol_synonym` links may be wrong (interval 6-35%).
Audit 4 below measures that fix.

## Audit 4: seed 0.23, run 14 (synonym validation)

**Change measured.** Enrichment run 14 applied a new rule for gene symbols that contain a
digit (`decide_symbol` and `_corroborate_symbol_mentions`):
- A hyphenated spelling of the approved symbol (IL-2, IGF-1) now counts as the approved
  symbol (`symbol_exact`).
- Any other synonym is kept as `symbol_synonym` only when the same synonym → target mapping
  (hyphens ignored) is confirmed by a linked drug's ChEMBL mechanism of action in at least 2
  trials. If the trial's own drug confirms it, the link becomes `symbol_corroborated`, as
  before. All other synonym links are dropped.
- The threshold of 2 was chosen before this audit as "more than one trial". It was not tuned.

| method | run 13 links | run 14 links |
|---|---:|---:|
| symbol_corroborated | 10,114 | 10,361 |
| symbol_exact | 4,182 | 4,895 |
| symbol_synonym | 5,630 | 3,266 |

Of the 7,260 synonym mentions held back for confirmation in run 14:
- 2,589 were confirmed by the trial's own drug;
- 3,266 were confirmed by other trials;
- 1,405 were dropped.

Some run-13 synonym links (1,413) are no longer linked at all; this count also includes small
shifts elsewhere in the run.

**Sample and method.** Three groups were sampled; the sample, grades and notes are in
`docs/audits/entity-links-seed0.23-run14.md`.
- 50 kept `symbol_synonym` links.
- 50 `symbol_exact` links: this group now also holds the hyphenated spellings.
- 50 of the 1,413 dropped links. These come from a copy of the run-13 links exported before
  run 14 started.

The 150 lines were shuffled and graded without their group, then unblinded. The reviewer is
Claude (an AI model), not a domain expert.

| group | correct | precision [95% Wilson] | errors |
|---|---:|---|---|
| symbol_synonym, kept | 47/50 | 0.94 [0.84, 0.98] | CYP3A → CYP3A4 ×3 |
| symbol_exact | 47/50 | 0.94 [0.84, 0.98] | PEX10 (psilocybin product code) → PEX10; CR1 (first complete remission) → CR1; PI3 (PI3 kinase) → PI3 |
| dropped (run-13 synonym links) | 37/50 correct | 0.74 [0.60, 0.84] | 13 wrong: product and protocol codes (BP1.3656, CT133, GS3-007a, HKT-500-US10); abbreviations of other things (C3G ×2, GT2 genotype, HIF-1 → SETD2, TORC1 → CRTC1, A2A receptor → IGKV2D-29, NK-1 receptor → B3GAT1); a typo (ERRB2 → ESRRB); a trial about ILD → SFTPA2 |

**Kept synonym links.**
- Precision rose from 21/25 (0.84 [0.65, 0.94], audit 3) to 47/50 (0.94 [0.84, 0.98]).
- The two intervals overlap, so the samples alone do not prove the gain.
- What they do show is where the gain comes from: none of the kept-group errors is a code,
  acronym or stage. All three are CYP3A, a subfamily name, counted wrong to stay
  conservative as in audit 3.
- CYP3A accounts for 93 of the 3,266 kept links (2.8%), so the sample over-represents it.

**Cost in recall.** About three in four dropped links were correct:
- 0.74 × 1,413 ≈ 1,050 correct links lost (interval ≈ 850–1,190).
- ≈ 370 wrong links removed (interval ≈ 230–565).
- The losses are synonyms that no linked drug's mechanism confirms:
  - CD markers: CD8 ×6, CD95, CD122, CD138, CD154, CD16A, CD32B;
  - PD-L2, NKG2D, C1-INH, ET-1, VEGFR1, MATE1;
  - disease names that are also gene aliases: CLN2, SCA1, IBM2, STGD1.

**`symbol_exact`.** It held 25/25 in audit 3 and now 47/50. None of its three errors is a
hyphenated spelling added by this change. All three are approved symbols that collide with
a product code or another abbreviation, so they are a pre-existing error rate that the
larger sample uncovered.

**Possible next steps, not done.** Each would need a fresh audit seed:
- Treat `CD` + number tokens as specific enough to keep without validation. 12 of the 37
  correct drops are CD markers, and none of the 13 wrong drops is. That pattern was read off
  this audit, so it would be tuned on it.
- Require corroboration for approved symbols that are short or code-like, such as PEX10,
  CR1 and PI3.

## What the audit does not cover

- **Recall.** Unresolved inputs are listed in `docs/data-quality-dev.md`. "Nab-paclitaxel" and
  regimen names such as FOLFIRINOX are the largest gaps.
- **Relations.** Associations and mechanisms are taken as Open Targets and ChEMBL assert them.
  Only their provenance and the datasource filter are TrialGraph's.
- **Publication–entity links.** These are exact MeSH id joins, so they are correct by
  construction, given the publication's own indexing.
