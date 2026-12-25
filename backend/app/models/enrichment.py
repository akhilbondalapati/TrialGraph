"""Publications, biomedical entities and their links (M6).

Design notes (see docs/adr/0005-entity-resolution.md):
- ``entities`` holds one row per concept, keyed by ``(entity_type, canonical_id)``. The
  canonical id is the most authoritative identifier available: an Open Targets id
  (EFO/MONDO for diseases, ChEMBL for drugs, Ensembl for targets) when resolution succeeds,
  otherwise the MeSH descriptor id from the trial record (``MESH:D...``). Nothing is created
  from free text alone.
- Every link records *how* it was made (``method``), a ``confidence`` per method, the exact
  source field and value, and the ingestion run. Links are never inferred transitively here;
  inference belongs to the graph layer (M7) and is labelled there.
- ``resolution_cache`` stores raw resolver answers per normalized term, so re-runs are cheap
  and every decision can be audited against what the source returned.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

ENTITY_TYPES = ("disease", "drug", "target")


class Publication(TimestampMixin, Base):
    """A PubMed record referenced by at least one trial."""

    __tablename__ = "publications"

    pmid: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    title: Mapped[str] = mapped_column(Text)
    abstract: Mapped[str | None] = mapped_column(Text)
    journal: Mapped[str | None] = mapped_column(Text)
    pub_year: Mapped[int | None] = mapped_column(SmallInteger, index=True)
    pub_date: Mapped[date | None] = mapped_column(Date)
    doi: Mapped[str | None] = mapped_column(String(200), index=True)
    pmcid: Mapped[str | None] = mapped_column(String(20))
    publication_types: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    # [{"ui": "D010190", "name": "Pancreatic Neoplasms", "major": false}, ...]
    mesh_headings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    # Trial ids the record itself lists in its DataBankList (ClinicalTrials.gov accessions).
    databank_nct_ids: Mapped[list[str]] = mapped_column(ARRAY(String(11)), default=list)
    content_hash: Mapped[str] = mapped_column(String(64))
    ingestion_run_id: Mapped[int | None] = mapped_column(ForeignKey("ingestion_runs.id"))


class Entity(TimestampMixin, Base):
    __tablename__ = "entities"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(20))  # disease | drug | target
    canonical_id: Mapped[str] = mapped_column(String(40))  # MONDO_0021040, CHEMBL..., ENSG...
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    # Type-specific fields from the source, e.g. drugType / maximumClinicalStage for drugs,
    # approvedSymbol / biotype for targets, therapeuticAreas for diseases.
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"))
    source_release: Mapped[str | None] = mapped_column(String(20))  # e.g. Open Targets 26.09
    ingestion_run_id: Mapped[int | None] = mapped_column(ForeignKey("ingestion_runs.id"))

    __table_args__ = (
        UniqueConstraint("entity_type", "canonical_id"),
        Index("ix_entities_type", "entity_type"),
        Index(
            "ix_entities_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )


class EntityAlias(Base):
    __tablename__ = "entity_aliases"

    entity_id: Mapped[int] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True
    )
    alias_norm: Mapped[str] = mapped_column(Text, primary_key=True)
    alias: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(
        String(30)
    )  # name | synonym | trade_name | symbol | mesh_term
    source: Mapped[str | None] = mapped_column(String(40))  # e.g. ChEMBL, AACT, HGNC, MeSH

    __table_args__ = (
        Index("ix_entity_aliases_alias_norm", "alias_norm"),
        Index(
            "ix_entity_aliases_alias_norm_trgm",
            "alias_norm",
            postgresql_using="gin",
            postgresql_ops={"alias_norm": "gin_trgm_ops"},
        ),
    )


class EntityXref(Base):
    __tablename__ = "entity_xrefs"

    entity_id: Mapped[int] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True
    )
    xref: Mapped[str] = mapped_column(String(80), primary_key=True)  # MESH:D010190, DRUGBANK:DB...

    __table_args__ = (Index("ix_entity_xrefs_xref", "xref"),)


class TrialEntityLink(Base):
    """A trial-entity association read from the trial record, with how it was resolved."""

    __tablename__ = "trial_entity_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    nct_id: Mapped[str] = mapped_column(ForeignKey("trials.nct_id", ondelete="CASCADE"))
    entity_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(20))  # condition | intervention | mentioned_target
    method: Mapped[str] = mapped_column(String(30))  # see app/enrichment/resolution.py
    confidence: Mapped[float] = mapped_column(Float)
    source_field: Mapped[str] = mapped_column(String(40))  # e.g. conditionBrowse.meshes
    source_value: Mapped[str] = mapped_column(Text)  # the exact string or id that was resolved
    ingestion_run_id: Mapped[int | None] = mapped_column(ForeignKey("ingestion_runs.id"))

    __table_args__ = (
        UniqueConstraint("nct_id", "entity_id", "role"),
        Index("ix_trial_entity_links_entity", "entity_id", "role"),
    )


class PublicationEntityLink(Base):
    """Publication-entity association via the record's own MeSH descriptors (xref match)."""

    __tablename__ = "publication_entity_links"

    pmid: Mapped[int] = mapped_column(
        ForeignKey("publications.pmid", ondelete="CASCADE"), primary_key=True
    )
    entity_id: Mapped[int] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True
    )
    mesh_ui: Mapped[str] = mapped_column(String(12))
    major_topic: Mapped[bool] = mapped_column(default=False)

    __table_args__ = (Index("ix_publication_entity_links_entity", "entity_id"),)


class EntityRelation(Base):
    """A source-asserted relation between two entities (e.g. drug inhibits target)."""

    __tablename__ = "entity_relations"

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"))
    predicate: Mapped[str] = mapped_column(String(40))  # targets | associated_with
    object_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"))
    # e.g. {"action_type": "INHIBITOR", "mechanism": "GTPase KRas inhibitor"} or
    # {"score": 0.46, "datasource_scores": {...}}
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Literature / label references from the source: [{"source": "PubMed", "ids": [...]}]
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"))
    source_release: Mapped[str | None] = mapped_column(String(20))
    ingestion_run_id: Mapped[int | None] = mapped_column(ForeignKey("ingestion_runs.id"))

    __table_args__ = (
        UniqueConstraint("subject_id", "predicate", "object_id"),
        Index("ix_entity_relations_object", "object_id", "predicate"),
    )


class ResolutionCache(Base):
    """Raw resolver responses, keyed by normalized term and entity kind."""

    __tablename__ = "resolution_cache"

    term_norm: Mapped[str] = mapped_column(Text, primary_key=True)
    entity_kind: Mapped[str] = mapped_column(String(20), primary_key=True)
    source_release: Mapped[str] = mapped_column(String(20), primary_key=True)
    term: Mapped[str] = mapped_column(Text)
    hits: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
