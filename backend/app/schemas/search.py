from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.trial import TrialSummary

SearchMode = Literal["lexical", "semantic", "hybrid"]


class InterpretedConstraint(BaseModel):
    kind: str
    text: str
    values: list[str]


class RecognizedEntity(BaseModel):
    key: str
    type: str
    name: str
    matched: str = Field(description="the query text that matched an alias")
    alias_kind: str


class QueryInterpretation(BaseModel):
    raw: str
    text: str
    extracted: list[InterpretedConstraint]
    applied_filters: dict[str, list[str] | str | bool | None]
    entities: list[RecognizedEntity] = Field(
        default=[],
        description="entities recognized in the query (used for ranking only when entities=true)",
    )
    entity_coverage: float | None = Field(
        default=None,
        description="share of the query's topical words the entities account for; scales "
        "the entity signal",
    )


class MatchedTerm(BaseModel):
    term: str
    fields: list[str]


class Explanation(BaseModel):
    """Why a result is here. Every signal that contributed is listed."""

    lexical_rank: int | None = None
    lexical_score: float | None = None
    semantic_rank: int | None = None
    semantic_similarity: float | None = None
    entity_rank: int | None = None
    matched_terms: list[MatchedTerm] = []
    entity_matches: list[str] = []
    signals: list[str] = []


class SearchResult(BaseModel):
    rank: int
    score: float
    trial: TrialSummary
    explanation: Explanation


class Facets(BaseModel):
    pool_size: int = Field(
        description="facet counts cover this many ranked candidates (the top of the ranking), "
        "not necessarily every match"
    )
    phase: dict[str, int]
    status: dict[str, int]
    study_type: dict[str, int]
    country: dict[str, int]


class SearchResponse(BaseModel):
    mode: SearchMode
    query: QueryInterpretation
    total: int
    total_is_estimate: bool
    page: int
    page_size: int
    results: list[SearchResult]
    facets: Facets | None
    timing_ms: dict[str, float]
