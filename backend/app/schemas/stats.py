"""Corpus statistics for the analytics dashboard."""

from datetime import datetime

from pydantic import BaseModel, Field


class Bucket(BaseModel):
    key: str
    count: int
    ref: str | None = Field(
        default=None, description="graph node key when the bucket is an entity, e.g. drug:CHEMBL…"
    )


class SourceStatus(BaseModel):
    key: str
    name: str
    license: str | None
    last_success: datetime | None
    runs: int


class Coverage(BaseModel):
    """How much of the corpus each enrichment reaches (counts of trials)."""

    trials: int
    with_condition_entity: int
    with_intervention_entity: int
    with_any_entity: int
    with_pubmed_reference: int
    with_stored_publication: int
    with_results: int


class Statistics(BaseModel):
    generated_at: datetime = Field(
        description="when these aggregates were computed; reused until the database is written to"
    )
    counts: dict[str, int]
    coverage: Coverage
    phase_distribution: list[Bucket] = Field(
        description="registry phase codes joined by '/'; "
        "NONE = no phase listed, NA = not applicable"
    )
    status_distribution: list[Bucket]
    study_type_distribution: list[Bucket]
    start_year_distribution: list[Bucket]
    enrollment_distribution: list[Bucket] = Field(description="actual or anticipated enrollment")
    top_conditions: list[Bucket] = Field(description="registry MeSH condition terms, non-ancestor")
    top_countries: list[Bucket]
    top_sponsors: list[Bucket] = Field(description="lead sponsors")
    top_drugs: list[Bucket] = Field(description="distinct trials testing the drug (resolved links)")
    top_targets: list[Bucket] = Field(
        description="distinct trials that mention the gene or test a drug that targets it "
        "(ChEMBL mechanism); one inference step"
    )
    link_methods: list[Bucket] = Field(description="trial-entity links by role/method")
    graph_edges: list[Bucket] = Field(
        description="graph edges by predicate; key ends in * if inferred"
    )
    sources: list[SourceStatus]
