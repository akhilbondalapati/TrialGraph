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

## What the audit does not cover

- **Recall.** Unresolved inputs are listed in `docs/data-quality-dev.md`. "Nab-paclitaxel" and
  regimen names such as FOLFIRINOX are the largest gaps.
- **Relations.** Associations and mechanisms are taken as Open Targets and ChEMBL assert them.
  Only their provenance and the datasource filter are TrialGraph's.
- **Publication–entity links.** These are exact MeSH id joins, so they are correct by
  construction, given the publication's own indexing.
