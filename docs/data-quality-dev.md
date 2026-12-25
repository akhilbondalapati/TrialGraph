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
| 2 | ctgov | dev | succeeded | 5100 | 0 | 0 | 5100 | 0 |
| 1 | ctgov | dev | succeeded | 5100 | 4653 | 0 | 447 | 0 |
