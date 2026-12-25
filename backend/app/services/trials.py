"""Trial read models. Every function issues a fixed number of queries regardless of page size
(no N+1): one for trials + sponsor, one per child collection, keyed by ``nct_id = ANY(...)``."""

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.models import (
    Organization,
    Trial,
    TrialIntervention,
    TrialLocation,
    TrialMeshTerm,
    TrialOutcome,
    TrialReference,
    TrialSponsor,
)
from app.schemas.trial import (
    InterventionOut,
    LocationOut,
    MeshTermOut,
    OutcomeOut,
    ReferenceOut,
    SponsorOut,
    TrialDetail,
    TrialSummary,
)

MAX_DETAIL_LOCATIONS = 200


def _interventions_by_trial(session: Session, ids: list[str]) -> dict[str, list[InterventionOut]]:
    out: dict[str, list[InterventionOut]] = defaultdict(list)
    rows = session.execute(
        select(TrialIntervention)
        .where(TrialIntervention.nct_id.in_(ids))
        .order_by(TrialIntervention.nct_id, TrialIntervention.id)
    ).scalars()
    for iv in rows:
        out[iv.nct_id].append(InterventionOut.model_validate(iv))
    return out


def get_summaries(session: Session, ids: list[str]) -> dict[str, TrialSummary]:
    if not ids:
        return {}
    rows = session.execute(
        select(Trial, Organization.name)
        .outerjoin(Organization, Organization.id == Trial.lead_sponsor_id)
        .where(Trial.nct_id.in_(ids))
    ).all()
    ivs = _interventions_by_trial(session, ids)
    return {t.nct_id: _summary(t, sponsor, ivs.get(t.nct_id, [])) for t, sponsor in rows}


def _summary(t: Trial, sponsor: str | None, ivs: list[InterventionOut]) -> TrialSummary:
    return TrialSummary(
        nct_id=t.nct_id,
        brief_title=t.brief_title,
        overall_status=t.overall_status,
        phases=t.phases,
        study_type=t.study_type,
        conditions=t.condition_names,
        interventions=ivs,
        lead_sponsor=sponsor,
        start_date=t.start_date,
        completion_date=t.completion_date,
        enrollment_count=t.enrollment_count,
        countries=t.countries,
        has_results=t.has_results,
    )


def get_detail(session: Session, nct_id: str) -> TrialDetail:
    nct_id = nct_id.upper()
    row = session.execute(
        select(Trial, Organization.name)
        .outerjoin(Organization, Organization.id == Trial.lead_sponsor_id)
        .where(Trial.nct_id == nct_id)
    ).first()
    if row is None:
        raise not_found("trial", nct_id)
    t, sponsor = row
    ivs = _interventions_by_trial(session, [nct_id]).get(nct_id, [])
    sponsors = [
        SponsorOut(name=n, org_class=c, role=r)
        for n, c, r in session.execute(
            select(Organization.name, Organization.org_class, TrialSponsor.role)
            .join(TrialSponsor, TrialSponsor.organization_id == Organization.id)
            .where(TrialSponsor.nct_id == nct_id)
            .order_by(TrialSponsor.role.desc())
        )
    ]
    location_count = session.execute(
        select(func.count()).select_from(TrialLocation).where(TrialLocation.nct_id == nct_id)
    ).scalar_one()
    locations = (
        session.execute(
            select(TrialLocation)
            .where(TrialLocation.nct_id == nct_id)
            .order_by(TrialLocation.country, TrialLocation.state, TrialLocation.city)
            .limit(MAX_DETAIL_LOCATIONS)
        )
        .scalars()
        .all()
    )
    outcomes = (
        session.execute(
            select(TrialOutcome).where(TrialOutcome.nct_id == nct_id).order_by(TrialOutcome.id)
        )
        .scalars()
        .all()
    )
    refs = (
        session.execute(
            select(TrialReference)
            .where(TrialReference.nct_id == nct_id)
            .order_by(TrialReference.pmid.desc())
        )
        .scalars()
        .all()
    )
    mesh = (
        session.execute(
            select(TrialMeshTerm)
            .where(TrialMeshTerm.nct_id == nct_id)
            .order_by(TrialMeshTerm.is_ancestor, TrialMeshTerm.kind, TrialMeshTerm.term)
        )
        .scalars()
        .all()
    )
    base = _summary(t, sponsor, ivs).model_dump(exclude={"source_url"})
    return TrialDetail(
        **base,
        official_title=t.official_title,
        acronym=t.acronym,
        brief_summary=t.brief_summary,
        detailed_description=t.detailed_description,
        why_stopped=t.why_stopped,
        allocation=t.allocation,
        intervention_model=t.intervention_model,
        primary_purpose=t.primary_purpose,
        masking=t.masking,
        enrollment_type=t.enrollment_type,
        primary_completion_date=t.primary_completion_date,
        first_posted_date=t.first_posted_date,
        last_update_posted_date=t.last_update_posted_date,
        dates_raw=t.dates_raw,
        eligibility_criteria=t.eligibility_criteria,
        sex=t.sex,
        minimum_age=t.minimum_age,
        maximum_age=t.maximum_age,
        healthy_volunteers=t.healthy_volunteers,
        keywords=t.keywords,
        sponsors=sponsors,
        mesh_terms=[MeshTermOut.model_validate(m) for m in mesh],
        locations=[LocationOut.model_validate(loc) for loc in locations],
        location_count=location_count,
        outcomes=[OutcomeOut.model_validate(o) for o in outcomes],
        references=[ReferenceOut.model_validate(r) for r in refs],
    )
