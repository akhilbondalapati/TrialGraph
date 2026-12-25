"""Corpus statistics for the analytics dashboard. Every number is a live database aggregate."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.db import get_db

router = APIRouter(tags=["statistics"])


def _scalar(db: Session, sql: str) -> int:
    return int(db.execute(text(sql)).scalar_one() or 0)


def _table_exists(db: Session, name: str) -> bool:
    return bool(db.execute(text("SELECT to_regclass(:n) IS NOT NULL"), {"n": name}).scalar())


@router.get("/statistics")
def statistics(db: Session = Depends(get_db)) -> dict[str, Any]:
    counts: dict[str, int] = {
        "trials": _scalar(db, "SELECT count(*) FROM trials"),
        "organizations": _scalar(db, "SELECT count(*) FROM organizations"),
        "locations": _scalar(db, "SELECT count(*) FROM trial_locations"),
        "trial_references": _scalar(db, "SELECT count(*) FROM trial_references"),
        "distinct_condition_mesh_terms": _scalar(
            db, "SELECT count(DISTINCT mesh_id) FROM trial_mesh_terms WHERE kind = 'condition'"
        ),
    }
    for table in ("entities", "relationships", "publications", "trial_embeddings"):
        if _table_exists(db, table):
            counts[table] = _scalar(db, f"SELECT count(*) FROM {table}")  # noqa: S608 - fixed names

    def dist(sql: str) -> list[dict[str, Any]]:
        return [{"key": str(k), "count": int(c)} for k, c in db.execute(text(sql))]

    return {
        "counts": counts,
        "phase_distribution": dist(
            "SELECT coalesce(nullif(array_to_string(phases, '/'), ''), 'N/A'), count(*) "
            "FROM trials GROUP BY 1 ORDER BY 2 DESC"
        ),
        "status_distribution": dist(
            "SELECT overall_status, count(*) FROM trials GROUP BY 1 ORDER BY 2 DESC"
        ),
        "study_type_distribution": dist(
            "SELECT coalesce(study_type, 'UNKNOWN'), count(*) FROM trials GROUP BY 1 ORDER BY 2 DESC"
        ),
        "top_conditions": dist(
            "SELECT term, count(*) FROM trial_mesh_terms WHERE kind = 'condition' AND NOT is_ancestor "
            "GROUP BY term ORDER BY 2 DESC, term LIMIT 15"
        ),
        "start_year_distribution": dist(
            "SELECT extract(year FROM start_date)::int, count(*) FROM trials "
            "WHERE start_date IS NOT NULL GROUP BY 1 ORDER BY 1"
        ),
        "sources": [
            dict(r._mapping)
            for r in db.execute(
                text(
                    "SELECT s.key, s.name, s.license, "
                    "max(r.finished_at) FILTER (WHERE r.status = 'succeeded') AS last_success, "
                    "count(r.id) AS runs FROM data_sources s LEFT JOIN ingestion_runs r ON r.source_id = s.id "
                    "GROUP BY s.id ORDER BY s.id"
                )
            )
        ],
    }
