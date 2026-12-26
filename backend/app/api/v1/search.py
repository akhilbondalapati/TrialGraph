from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import StringConstraints
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.embeddings.encoder import MODELS
from app.schemas.search import SearchMode, SearchResponse
from app.search.engine import search
from app.search.filters import SearchFilters

router = APIRouter(tags=["search"])
_MAX_Q = get_settings().max_query_length
_MAX_PAGE = get_settings().max_page_size
MAX_RESULT_WINDOW = 1000  # deepest result reachable by pagination

# at most 20 values per filter, each at most 200 characters
StrList = Annotated[list[Annotated[str, StringConstraints(max_length=200)]], Query(max_length=20)]


def filters_dep(
    phase: StrList = [],  # noqa: B006 - FastAPI query list default
    status: StrList = [],  # noqa: B006
    study_type: StrList = [],  # noqa: B006
    condition: StrList = [],  # noqa: B006
    intervention: StrList = [],  # noqa: B006
    country: StrList = [],  # noqa: B006
    state: StrList = [],  # noqa: B006
    city: StrList = [],  # noqa: B006
    sponsor: StrList = [],  # noqa: B006
    start_from: date | None = None,
    start_to: date | None = None,
    has_results: bool | None = None,
) -> SearchFilters:
    if start_from and start_to and start_from > start_to:
        raise ApiError(422, "validation_error", "start_from must be <= start_to")
    return SearchFilters(
        phases=[p.upper() for p in phase],
        statuses=[s.upper() for s in status],
        study_types=[s.upper() for s in study_type],
        conditions=condition,
        interventions=intervention,
        countries=country,
        states=state,
        cities=city,
        sponsors=sponsor,
        start_from=start_from,
        start_to=start_to,
        has_results=has_results,
    )


@router.get("/search", response_model=SearchResponse)
def search_trials(
    q: Annotated[str, Query(max_length=_MAX_Q, description="Natural-language query")] = "",
    mode: SearchMode = "hybrid",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=_MAX_PAGE)] = 20,
    parse: Annotated[bool, Query(description="Extract phase/status/location from q")] = True,
    facets: bool = True,
    model: Annotated[
        str | None,
        Query(
            pattern=r"^[a-z0-9-]{1,40}$",
            description="Embedding model key for semantic/hybrid (default: server setting)",
        ),
    ] = None,
    entities: Annotated[
        bool,
        Query(
            description="Also rank trials linked to entities recognized in q (and, for genes, "
            "trials of drugs that target them). On by default since M7 (docs/BENCHMARKS.md, "
            "section 1b). Recognized entities are reported either way."
        ),
    ] = True,
    filters: SearchFilters = Depends(filters_dep),
    db: Session = Depends(get_db),
) -> SearchResponse:
    """Ranked clinical trial search. ``mode``: lexical (full-text), semantic (embeddings) or
    hybrid (reciprocal rank fusion of both). ``model`` picks the embedding model."""
    if page * page_size > MAX_RESULT_WINDOW:
        raise ApiError(422, "validation_error", f"page * page_size must be <= {MAX_RESULT_WINDOW}")
    if not q.strip() and filters.is_empty():
        raise ApiError(422, "validation_error", "provide a query (q) or at least one filter")
    if model is not None and model not in MODELS:
        raise ApiError(422, "validation_error", f"unknown model; known: {sorted(MODELS)}")
    return search(
        db,
        q.strip(),
        filters,
        mode=mode,
        page=page,
        page_size=page_size,
        parse=parse,
        with_facets=facets,
        model=model,
        entities=entities,
    )
