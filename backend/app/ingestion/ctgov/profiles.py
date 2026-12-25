"""Named ingestion profiles: reproducible definitions of *which* trials to ingest.

``dev`` is a topic-focused sample (a few thousand trials) covering the demo queries.
``full`` is the scaled corpus definition used for benchmarks (see docs/DATA_SOURCES.md).
"""

from typing import Any

DevQuery = dict[str, Any]

DEV_QUERIES: list[DevQuery] = [
    {"params": {"query.cond": "pancreatic cancer"}, "max_studies": 400},
    {"params": {"query.term": "KRAS"}, "max_studies": 400},
    {"params": {"query.cond": "non-small cell lung cancer"}, "max_studies": 600},
    {"params": {"query.intr": "pembrolizumab"}, "max_studies": 400},
    {
        "params": {
            "query.cond": "nonalcoholic steatohepatitis OR metabolic dysfunction-associated steatohepatitis OR nonalcoholic fatty liver disease"
        },
        "max_studies": 400,
    },
    {
        "params": {
            "query.intr": "semaglutide OR tirzepatide OR liraglutide OR dulaglutide OR exenatide"
        },
        "max_studies": 300,
    },
    {"params": {"query.term": "HER2"}, "max_studies": 400},
    {"params": {"query.cond": "Alzheimer Disease"}, "max_studies": 500},
    {"params": {"query.term": "BRCA1 OR BRCA2"}, "max_studies": 300},
    {"params": {"query.cond": "melanoma"}, "max_studies": 300},
    {"params": {"query.cond": "breast cancer"}, "max_studies": 300},
    {"params": {"query.cond": "type 2 diabetes"}, "max_studies": 250},
    {"params": {"query.cond": "multiple myeloma"}, "max_studies": 200},
    {"params": {"query.cond": "heart failure"}, "max_studies": 200},
    {"params": {"query.cond": "rheumatoid arthritis"}, "max_studies": 150},
]

# Scaled corpus: interventional drug/biological trials that started in 2008 or later.
FULL_QUERIES: list[DevQuery] = [
    {
        "params": {
            "filter.advanced": (
                "AREA[StudyType]INTERVENTIONAL AND "
                "(AREA[InterventionType]DRUG OR AREA[InterventionType]BIOLOGICAL) AND "
                "AREA[StartDate]RANGE[2008-01-01,MAX]"
            ),
        },
        "max_studies": None,
    }
]

PROFILES: dict[str, list[DevQuery]] = {"dev": DEV_QUERIES, "full": FULL_QUERIES}
