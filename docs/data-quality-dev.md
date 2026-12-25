# Data quality report

Percentages are of trials, except location checks (of locations).

| check | count | % |
|---|---:|---:|
| trials | 4653 | 100.0 |
| missing_brief_summary | 0 | 0.0 |
| missing_conditions | 1 | 0.02 |
| interventional_missing_phase | 0 | 0.0 |
| missing_start_date | 28 | 0.6 |
| completion_before_start | 0 | 0.0 |
| missing_enrollment | 51 | 1.1 |
| zero_enrollment_actual | 138 | 2.97 |
| no_locations | 370 | 7.95 |
| locations | 80787 | 100.0 |
| locations_without_geo | 2202 | 2.73 |
| no_condition_mesh | 431 | 9.26 |
| empty_search_vector | 0 | 0.0 |
| possible_duplicate_titles | 1 | 0.02 |
| raw_records_missing | 0 | 0.0 |
| hash_mismatch_raw_vs_trial | 0 | 0.0 |

## overall_status

| value | trials |
|---|---:|
| COMPLETED | 2139 |
| RECRUITING | 727 |
| UNKNOWN | 613 |
| TERMINATED | 420 |
| ACTIVE_NOT_RECRUITING | 325 |
| NOT_YET_RECRUITING | 232 |
| WITHDRAWN | 139 |
| ENROLLING_BY_INVITATION | 29 |
| SUSPENDED | 14 |
| NO_LONGER_AVAILABLE | 10 |
| TEMPORARILY_NOT_AVAILABLE | 2 |
| APPROVED_FOR_MARKETING | 2 |
| AVAILABLE | 1 |

## study_type

| value | trials |
|---|---:|
| INTERVENTIONAL | 3679 |
| OBSERVATIONAL | 959 |
| EXPANDED_ACCESS | 15 |

## phase

| value | trials |
|---|---:|
| PHASE2 | 1069 |
| (none) | 974 |
| NA | 915 |
| PHASE1 | 597 |
| PHASE3 | 496 |
| PHASE1/PHASE2 | 294 |
| PHASE4 | 191 |
| PHASE2/PHASE3 | 59 |
| EARLY_PHASE1 | 58 |

## Recent ingestion runs

| id | source | mode | status | received | inserted | updated | unchanged | rejected |
|---|---|---|---|---:|---:|---:|---:|---:|
| 9 | opentargets | enrich | succeeded | None | None | None | None | None |
| 8 | opentargets | enrich | succeeded | None | None | None | None | None |
| 7 | opentargets | enrich | succeeded | None | None | None | None | None |
| 6 | opentargets | enrich | succeeded | None | None | None | None | None |
| 5 | opentargets | enrich | succeeded | None | None | None | None | None |

## entities by type and source

| value | count |
|---|---:|
| disease / mesh | 419 |
| disease / opentargets | 781 |
| drug / opentargets | 1119 |
| target / opentargets | 821 |

## trial links by role and method

| value | count |
|---|---:|
| condition / mesh_entity | 2094 |
| condition / mesh_name_unique | 1433 |
| condition / mesh_xref | 5985 |
| condition / name_unique | 66 |
| intervention / name_split_unique | 100 |
| intervention / name_unique | 4926 |
| mentioned_target / symbol_corroborated | 635 |
| mentioned_target / symbol_exact | 151 |
| mentioned_target / symbol_synonym | 378 |

## relations by predicate

| value | count |
|---|---:|
| associated_with | 32101 |
| targets | 2235 |

## coverage

| value | count |
|---|---:|
| publication-entity links (MeSH) | 10842 |
| cited PMIDs | 7375 |
| publications stored | 7371 |
| trials with a drug/biological intervention | 2935 |
| entity aliases | 24106 |
| trials naming a target | 867 |
| entity xrefs | 40802 |
| trials with a condition entity | 4284 |
| publications with abstract | 7071 |
| trials with a drug entity | 2385 |

## Entity resolution decisions (Open Targets 26.09)

| input | outcome | inputs |
|---|---|---:|
| condition:conditions | ambiguous | 3 |
| condition:conditions | name_unique | 66 |
| condition:conditions | unresolved | 602 |
| intervention:interventions.name | ambiguous | 143 |
| intervention:interventions.name | name_split_unique | 594 |
| intervention:interventions.name | name_unique | 4005 |
| intervention:interventions.name | unresolved | 1710 |
| mentioned_target:title/keywords | corroborated_after_relations | 635 |
| mentioned_target:title/keywords | dropped_letters_only_uncorroborated | 557 |
| mentioned_target:title/keywords | symbol_exact | 416 |
| mentioned_target:title/keywords | symbol_letters_approved | 327 |
| mentioned_target:title/keywords | symbol_letters_synonym | 468 |
| mentioned_target:title/keywords | symbol_synonym | 583 |
| condition:conditionBrowse.meshes | mesh_entity | 2663 |
| condition:conditionBrowse.meshes | mesh_name_unique | 1440 |
| condition:conditionBrowse.meshes | mesh_xref | 5417 |
| intervention:interventionBrowse.meshes | ambiguous | 14 |
| intervention:interventionBrowse.meshes | name_unique | 4541 |
| intervention:interventionBrowse.meshes | unresolved | 1712 |

## Most frequent unresolved inputs (top 10 per input)

| input | value | trials | reason |
|---|---|---:|---|
| condition:conditions | Non-Squamous Non-Small Cell Lung Cancer | 9 | no exact match |
| condition:conditions | Advanced Solid Tumor | 8 | no exact match |
| condition:conditions | HER2-positive Breast Cancer | 8 | no exact match |
| condition:conditions | Breast Cancer Metastatic | 6 | no exact match |
| condition:conditions | Healthy | 6 | no exact match |
| condition:conditions | Locally Advanced Pancreatic Cancer | 5 | no exact match |
| condition:conditions | BRCA1 Mutation | 5 | no exact match |
| condition:conditions | BRCA2 Mutation | 5 | no exact match |
| condition:conditions | Anatomic Stage III Breast Cancer AJCC v8 | 5 | no exact match |
| condition:conditions | Advanced Solid Tumors | 4 | no exact match |
| intervention:interventions.name | Nab-paclitaxel | 12 | no exact match |
| intervention:interventions.name | Placebo Oral Tablet | 8 | no exact match |
| intervention:interventions.name | Cisplatin / Abiplatin / Blastolem / Briplatin / CDDP / Cis-diammine-dichloroplatinum / Cis-diamminedichloridoplatinum /  | 6 | conflict: names resolve to 2 different drugs |
| intervention:interventions.name | Nab paclitaxel | 6 | no exact match |
| intervention:interventions.name | Immunotherapy | 5 | no exact match |
| intervention:interventions.name | FOLFIRINOX | 4 | no exact match |
| intervention:interventions.name | S-1 | 4 | no exact match |
| intervention:interventions.name | insulin NPH | 4 | no exact match |
| intervention:interventions.name | MK-4830 | 4 | no exact match |
| intervention:interventions.name | Dexamethasone / Decadron | 3 | ambiguous: one name matches 2 drugs |
| intervention:interventionBrowse.meshes | D011878 Radiotherapy | 58 | no exact match |
| intervention:interventionBrowse.meshes | C520255 130-nm albumin-bound paclitaxel | 49 | no exact match |
| intervention:interventionBrowse.meshes | D004358 Drug Therapy | 45 | no exact match |
| intervention:interventionBrowse.meshes | D009682 Magnetic Resonance Spectroscopy | 43 | no exact match |
| intervention:interventionBrowse.meshes | D001800 Blood Specimen Collection | 39 | no exact match |
| intervention:interventionBrowse.meshes | D013048 Specimen Handling | 37 | no exact match |
| intervention:interventionBrowse.meshes | D001706 Biopsy | 32 | no exact match |
| intervention:interventionBrowse.meshes | D013660 Taxes | 31 | no exact match |
| intervention:interventionBrowse.meshes | D000068196 Albumin-Bound Paclitaxel | 30 | no exact match |
| intervention:interventionBrowse.meshes | D016634 Radiosurgery | 25 | no exact match |
