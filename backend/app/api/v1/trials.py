from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.search import filters_dep
from app.core.config import get_settings
from app.core.db import get_db
from app.models import Trial
from app.schemas.common import Page
from app.schemas.entity import TrialEntitiesResponse
from app.schemas.trial import TrialDetail, TrialSummary
from app.search.filters import SearchFilters, filter_clauses
from app.services.entities import trial_entities
from app.services.trials import get_detail, get_summaries

router = APIRouter(tags=["trials"])
NctId = Annotated[str, Path(pattern=r"^[Nn][Cc][Tt]\d{8}$")]

SORTS: dict[str, Any] = {
    "last_update": Trial.last_update_posted_date.desc().nulls_last(),
    "start_date": Trial.start_date.desc().nulls_last(),
    "enrollment": Trial.enrollment_count.desc().nulls_last(),
}


@router.get("/trials", response_model=Page[TrialSummary])
def list_trials(
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=get_settings().max_page_size)] = 20,
    sort: Literal["last_update", "start_date", "enrollment"] = "last_update",
    filters: SearchFilters = Depends(filters_dep),
    db: Session = Depends(get_db),
) -> Page[TrialSummary]:
    """Browse trials with structured filters (no ranking)."""
    clauses = filter_clauses(filters)
    total = db.execute(select(func.count()).select_from(Trial).where(*clauses)).scalar_one()
    ids = (
        db.execute(
            select(Trial.nct_id)
            .where(*clauses)
            .order_by(SORTS[sort], Trial.nct_id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    summaries = get_summaries(db, list(ids))
    return Page(
        items=[summaries[i] for i in ids if i in summaries],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/trials/{nct_id}", response_model=TrialDetail)
def trial_detail(nct_id: NctId, db: Session = Depends(get_db)) -> TrialDetail:
    """Full trial record with conditions, interventions, locations, outcomes and references."""
    return get_detail(db, nct_id)


@router.get("/trials/{nct_id}/entities", response_model=TrialEntitiesResponse)
def trial_entity_links(nct_id: NctId, db: Session = Depends(get_db)) -> TrialEntitiesResponse:
    """Diseases, drugs and targets resolved from the trial record, with method and confidence."""
    return trial_entities(db, nct_id)
