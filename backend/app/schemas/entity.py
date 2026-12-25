from datetime import date
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.trial import TrialSummary


class EntityRef(BaseModel):
    key: str = Field(description="graph node key, e.g. drug:CHEMBL3137343")
    type: str
    canonical_id: str
    name: str
    source_url: str | None


class EntitySearchHit(EntityRef):
    matched: str = Field(description="the name, alias or identifier that matched the query")
    match_kind: str = Field(description="identifier | name | synonym | trade_name | symbol | ...")
    match: str = Field(description="exact | prefix | fuzzy")
    similarity: float
    trial_count: int


class EntitySearchResponse(BaseModel):
    query: str
    results: list[EntitySearchHit]


class AliasOut(BaseModel):
    alias: str
    kind: str
    source: str | None


class SourceOut(BaseModel):
    key: str
    name: str
    url: str
    license: str
    release: str | None


class EntityDetail(EntityRef):
    description: str | None
    attributes: dict[str, Any]
    aliases: list[AliasOut]
    xrefs: list[str]
    source: SourceOut
    trial_links: dict[str, int] = Field(description="linked trials per role")
    publication_count: int
    relation_counts: dict[str, int] = Field(description="source-asserted relations per predicate")
    graph_degree: int


class EntityLinkOut(BaseModel):
    role: str = Field(description="condition | intervention | mentioned_target")
    method: str = Field(description="how the trial field was resolved (docs/adr/0005)")
    confidence: float
    source_field: str
    source_value: str


class EntityTrial(BaseModel):
    trial: TrialSummary
    link: EntityLinkOut


class EntityTrialsResponse(BaseModel):
    entity: EntityRef
    total: int
    page: int
    page_size: int
    items: list[EntityTrial]


class PublicationOut(BaseModel):
    pmid: int
    title: str
    journal: str | None
    pub_year: int | None
    pub_date: date | None
    doi: str | None
    pmcid: str | None
    publication_types: list[str]
    source_url: str


class EntityPublication(BaseModel):
    publication: PublicationOut
    mesh_ui: str
    major_topic: bool


class EntityPublicationsResponse(BaseModel):
    entity: EntityRef
    total: int
    page: int
    page_size: int
    items: list[EntityPublication]


class TrialEntity(BaseModel):
    entity: EntityRef
    link: EntityLinkOut


class TrialEntitiesResponse(BaseModel):
    nct_id: str
    items: list[TrialEntity]


class PublicationDetail(PublicationOut):
    abstract: str | None
    mesh_headings: list[dict[str, Any]]
    cited_by_trials: list[str]
    entities: list[EntityRef]
