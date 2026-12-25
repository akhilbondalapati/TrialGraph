"""Normalized clinical trial schema (source: ClinicalTrials.gov API v2).

Design notes (see docs/DATABASE.md):
- ``trials`` is keyed by the NCT id, the registry's stable public identifier.
- Child collections (conditions, interventions, locations, outcomes, references, MeSH terms)
  are replaced wholesale when a trial's content hash changes: simpler and safer than diffing,
  and only changed trials are touched.
- A few arrays are denormalized onto ``trials`` (condition/intervention names, MeSH terms,
  countries) because the full-text trigger and the hot filters need them without joins.
- ``trial_source_records`` keeps the raw payload (minus contact PII) so normalization can be
  re-run without re-fetching.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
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
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    name_norm: Mapped[str] = mapped_column(Text, unique=True)
    org_class: Mapped[str | None] = mapped_column(String(30))  # INDUSTRY, NIH, OTHER, ...

    __table_args__ = (
        Index(
            "ix_organizations_name_trgm",
            "name_norm",
            postgresql_using="gin",
            postgresql_ops={"name_norm": "gin_trgm_ops"},
        ),
    )


class Trial(TimestampMixin, Base):
    __tablename__ = "trials"

    nct_id: Mapped[str] = mapped_column(String(11), primary_key=True)
    brief_title: Mapped[str] = mapped_column(Text)
    official_title: Mapped[str | None] = mapped_column(Text)
    acronym: Mapped[str | None] = mapped_column(Text)
    brief_summary: Mapped[str | None] = mapped_column(Text)
    detailed_description: Mapped[str | None] = mapped_column(Text)

    overall_status: Mapped[str] = mapped_column(String(40), index=True)
    why_stopped: Mapped[str | None] = mapped_column(Text)
    study_type: Mapped[str | None] = mapped_column(String(30), index=True)
    phases: Mapped[list[str]] = mapped_column(ARRAY(String(20)), default=list)
    allocation: Mapped[str | None] = mapped_column(String(30))
    intervention_model: Mapped[str | None] = mapped_column(String(40))
    primary_purpose: Mapped[str | None] = mapped_column(String(40))
    masking: Mapped[str | None] = mapped_column(String(30))
    enrollment_count: Mapped[int | None] = mapped_column(Integer)
    enrollment_type: Mapped[str | None] = mapped_column(String(20))

    start_date: Mapped[date | None] = mapped_column(Date, index=True)
    primary_completion_date: Mapped[date | None] = mapped_column(Date)
    completion_date: Mapped[date | None] = mapped_column(Date)
    first_posted_date: Mapped[date | None] = mapped_column(Date)
    last_update_posted_date: Mapped[date | None] = mapped_column(Date, index=True)
    # Raw strings preserve precision ("2020-05" vs "2020-05-14") and the ACTUAL/ESTIMATED type.
    dates_raw: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    has_results: Mapped[bool] = mapped_column(Boolean, default=False)

    eligibility_criteria: Mapped[str | None] = mapped_column(Text)
    sex: Mapped[str | None] = mapped_column(String(10))
    minimum_age: Mapped[str | None] = mapped_column(Text)
    maximum_age: Mapped[str | None] = mapped_column(Text)
    healthy_volunteers: Mapped[bool | None] = mapped_column(Boolean)
    std_ages: Mapped[list[str]] = mapped_column(ARRAY(String(20)), default=list)

    lead_sponsor_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    keywords: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    # Denormalized for full-text weighting and fast filtering.
    condition_names: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    intervention_names: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    mesh_terms: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    countries: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)

    content_hash: Mapped[str] = mapped_column(String(64))
    last_ingestion_run_id: Mapped[int | None] = mapped_column(ForeignKey("ingestion_runs.id"))
    # Maintained by trigger trials_search_vector_update (migration 0002).
    search_vector: Mapped[Any] = mapped_column(TSVECTOR, nullable=True)

    __table_args__ = (
        Index("ix_trials_search_vector", "search_vector", postgresql_using="gin"),
        Index("ix_trials_phases", "phases", postgresql_using="gin"),
        Index("ix_trials_countries", "countries", postgresql_using="gin"),
    )


class TrialSourceRecord(Base):
    __tablename__ = "trial_source_records"

    nct_id: Mapped[str] = mapped_column(
        ForeignKey("trials.nct_id", ondelete="CASCADE"), primary_key=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    content_hash: Mapped[str] = mapped_column(String(64))
    source_version: Mapped[str | None] = mapped_column(String(40))  # API data timestamp
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ingestion_run_id: Mapped[int | None] = mapped_column(ForeignKey("ingestion_runs.id"))


class TrialSponsor(Base):
    __tablename__ = "trial_sponsors"

    nct_id: Mapped[str] = mapped_column(
        ForeignKey("trials.nct_id", ondelete="CASCADE"), primary_key=True
    )
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id"), primary_key=True, index=True
    )
    role: Mapped[str] = mapped_column(String(20))  # lead | collaborator


class TrialCondition(Base):
    __tablename__ = "trial_conditions"

    id: Mapped[int] = mapped_column(primary_key=True)
    nct_id: Mapped[str] = mapped_column(ForeignKey("trials.nct_id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    name: Mapped[str] = mapped_column(Text)  # as registered
    name_norm: Mapped[str] = mapped_column(Text, index=True)

    __table_args__ = (UniqueConstraint("nct_id", "name_norm"),)


class TrialIntervention(Base):
    __tablename__ = "trial_interventions"

    id: Mapped[int] = mapped_column(primary_key=True)
    nct_id: Mapped[str] = mapped_column(ForeignKey("trials.nct_id", ondelete="CASCADE"))
    intervention_type: Mapped[str] = mapped_column(String(30))  # DRUG, BIOLOGICAL, DEVICE...
    name: Mapped[str] = mapped_column(Text)
    name_norm: Mapped[str] = mapped_column(Text, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    other_names: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    arm_group_labels: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)

    __table_args__ = (UniqueConstraint("nct_id", "intervention_type", "name_norm"),)


class TrialMeshTerm(Base):
    """MeSH descriptors assigned by ClinicalTrials.gov (derivedSection browse modules)."""

    __tablename__ = "trial_mesh_terms"

    nct_id: Mapped[str] = mapped_column(
        ForeignKey("trials.nct_id", ondelete="CASCADE"), primary_key=True
    )
    mesh_id: Mapped[str] = mapped_column(String(12), primary_key=True, index=True)
    kind: Mapped[str] = mapped_column(String(12), primary_key=True)  # condition | intervention
    term: Mapped[str] = mapped_column(Text)
    is_ancestor: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (Index("ix_trial_mesh_terms_lower_term", func.lower(term)),)


class TrialLocation(Base):
    __tablename__ = "trial_locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    nct_id: Mapped[str] = mapped_column(ForeignKey("trials.nct_id", ondelete="CASCADE"), index=True)
    facility: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(String(40))
    city: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str | None] = mapped_column(Text)
    zip: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(Text)
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)

    __table_args__ = (Index("ix_trial_locations_country_state", "country", "state"),)


class TrialOutcome(Base):
    __tablename__ = "trial_outcomes"

    id: Mapped[int] = mapped_column(primary_key=True)
    nct_id: Mapped[str] = mapped_column(ForeignKey("trials.nct_id", ondelete="CASCADE"), index=True)
    outcome_type: Mapped[str] = mapped_column(String(10))  # primary | secondary | other
    measure: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    time_frame: Mapped[str | None] = mapped_column(Text)


class TrialReference(Base):
    """Publications cited by a trial record (PMIDs). Publication metadata lives in M6 tables."""

    __tablename__ = "trial_references"

    nct_id: Mapped[str] = mapped_column(
        ForeignKey("trials.nct_id", ondelete="CASCADE"), primary_key=True
    )
    pmid: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    reference_type: Mapped[str | None] = mapped_column(String(20))  # BACKGROUND | RESULT | DERIVED
    citation: Mapped[str | None] = mapped_column(Text)
