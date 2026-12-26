"""Structured filters shared by every retrieval mode.

Each retriever (lexical, semantic, hybrid) appends ``filter_clauses(...)`` to its candidate
query, so a filter means exactly the same thing in every mode.
"""

from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, and_, exists, func, or_, select

from app.core.text import normalize_name
from app.models import (
    Organization,
    Trial,
    TrialCondition,
    TrialIntervention,
    TrialLocation,
    TrialMeshTerm,
    TrialSponsor,
)


class SearchFilters(BaseModel):
    phases: list[str] = Field(default_factory=list)
    statuses: list[str] = Field(default_factory=list)
    study_types: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)  # registered name or MeSH term
    interventions: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    states: list[str] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list)
    sponsors: list[str] = Field(default_factory=list)  # substring of sponsor name
    start_from: date | None = None
    start_to: date | None = None
    has_results: bool | None = None

    def is_empty(self) -> bool:
        return not any(v not in (None, []) for v in self.model_dump().values())


# Phase filter value and facet key for trials that list no phase at all (observational and
# expanded-access studies). Distinct from the registry's own NA ("not applicable").
NO_PHASE = "NONE"


def filter_clauses(f: SearchFilters, t: type[Trial] = Trial) -> list[ColumnElement[bool]]:
    clauses: list[ColumnElement[bool]] = []
    if f.phases:
        listed = [p for p in f.phases if p != NO_PHASE]
        parts: list[ColumnElement[bool]] = []
        if listed:
            parts.append(t.phases.overlap(listed))
        if NO_PHASE in f.phases:
            parts.append(func.cardinality(t.phases) == 0)
        clauses.append(or_(*parts))
    if f.statuses:
        clauses.append(t.overall_status.in_(f.statuses))
    if f.study_types:
        clauses.append(t.study_type.in_(f.study_types))
    if f.countries:
        clauses.append(t.countries.overlap(f.countries))
    if f.start_from:
        clauses.append(t.start_date >= f.start_from)
    if f.start_to:
        clauses.append(t.start_date <= f.start_to)
    if f.has_results is not None:
        clauses.append(t.has_results.is_(f.has_results))
    if f.conditions:
        names = [normalize_name(c) for c in f.conditions]
        clauses.append(
            or_(
                exists().where(
                    TrialCondition.nct_id == t.nct_id, TrialCondition.name_norm.in_(names)
                ),
                exists().where(
                    TrialMeshTerm.nct_id == t.nct_id,
                    TrialMeshTerm.kind == "condition",
                    func.lower(TrialMeshTerm.term).in_(names),
                ),
            )
        )
    if f.interventions:
        names = [normalize_name(c) for c in f.interventions]
        clauses.append(
            or_(
                exists().where(
                    TrialIntervention.nct_id == t.nct_id, TrialIntervention.name_norm.in_(names)
                ),
                exists().where(
                    TrialMeshTerm.nct_id == t.nct_id,
                    TrialMeshTerm.kind == "intervention",
                    func.lower(TrialMeshTerm.term).in_(names),
                ),
            )
        )
    if f.states or f.cities:
        loc = [TrialLocation.nct_id == t.nct_id]
        if f.states:
            loc.append(func.lower(TrialLocation.state).in_([s.lower() for s in f.states]))
        if f.cities:
            loc.append(func.lower(TrialLocation.city).in_([c.lower() for c in f.cities]))
        clauses.append(exists().where(and_(*loc)))
    if f.sponsors:
        clauses.append(
            exists(
                select(1)
                .select_from(TrialSponsor)
                .join(Organization, Organization.id == TrialSponsor.organization_id)
                .where(
                    TrialSponsor.nct_id == t.nct_id,
                    or_(
                        *[
                            Organization.name_norm.contains(normalize_name(s), autoescape=True)
                            for s in f.sponsors
                        ]
                    ),
                )
            )
        )
    return clauses
