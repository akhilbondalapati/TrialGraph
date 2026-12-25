from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.schemas.entity import (
    EntityDetail,
    EntityPublicationsResponse,
    EntitySearchResponse,
    EntityTrialsResponse,
    PublicationDetail,
)
from app.services import entities as svc

router = APIRouter(tags=["entities"])

EntityType = Literal["disease", "drug", "target"]
CanonicalId = Annotated[str, Path(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_:.\-]+$")]


@router.get("/entities", response_model=EntitySearchResponse)
def search_entities(
    q: Annotated[str, Query(min_length=1, max_length=200)],
    type: Annotated[list[EntityType] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    db: Session = Depends(get_db),
) -> EntitySearchResponse:
    """Find diseases, drugs and targets by identifier, name, synonym, trade name or symbol."""
    return EntitySearchResponse(
        query=q, results=svc.search_entities(db, q, sorted(set(type or [])), limit)
    )


@router.get("/entities/{entity_type}/{canonical_id}", response_model=EntityDetail)
def entity_detail(
    entity_type: EntityType, canonical_id: CanonicalId, db: Session = Depends(get_db)
) -> EntityDetail:
    """An entity with its aliases, cross-references, source release and link counts."""
    return svc.entity_detail(db, entity_type, canonical_id)


@router.get("/entities/{entity_type}/{canonical_id}/trials", response_model=EntityTrialsResponse)
def entity_trials(
    entity_type: EntityType,
    canonical_id: CanonicalId,
    role: Literal["condition", "intervention", "mentioned_target"] | None = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> EntityTrialsResponse:
    """Trials linked to the entity, each with how the link was made and its confidence."""
    return svc.entity_trials(db, entity_type, canonical_id, role, page, page_size)


@router.get(
    "/entities/{entity_type}/{canonical_id}/publications",
    response_model=EntityPublicationsResponse,
)
def entity_publications(
    entity_type: EntityType,
    canonical_id: CanonicalId,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
) -> EntityPublicationsResponse:
    """Trial-cited publications indexed with the entity's MeSH descriptor."""
    return svc.entity_publications(db, entity_type, canonical_id, page, page_size)


@router.get("/publications/{pmid}", response_model=PublicationDetail)
def publication_detail(
    pmid: Annotated[int, Path(ge=1, le=99_999_999)], db: Session = Depends(get_db)
) -> PublicationDetail:
    """A PubMed record with the trials that cite it and the entities it is indexed with."""
    return svc.publication_detail(db, pmid)
