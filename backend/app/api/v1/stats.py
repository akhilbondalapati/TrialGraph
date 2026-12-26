"""Corpus statistics for the analytics dashboard.

Every number is a database aggregate. At 188k trials computing them takes seconds, so the
response is cached per process and recomputed when the database has been written to since:
the fingerprint is the cumulative insert/update/delete counters of the user tables, which
PostgreSQL publishes with a delay of up to about a second.
"""

import threading
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.schemas.stats import Bucket, Coverage, SourceStatus, Statistics

router = APIRouter(tags=["statistics"])

TOP_N = 15

COUNTS_SQL = """
SELECT
  (SELECT count(*) FROM trials) AS trials,
  (SELECT count(*) FROM organizations) AS organizations,
  (SELECT count(*) FROM trial_locations) AS locations,
  (SELECT count(*) FROM trial_references) AS trial_references,
  (SELECT count(DISTINCT mesh_id) FROM trial_mesh_terms WHERE kind = 'condition')
    AS distinct_condition_mesh_terms,
  (SELECT count(*) FROM publications) AS publications,
  (SELECT count(*) FROM entities) AS entities,
  (SELECT count(*) FROM entities WHERE entity_type = 'disease') AS diseases,
  (SELECT count(*) FROM entities WHERE entity_type = 'drug') AS drugs,
  (SELECT count(*) FROM entities WHERE entity_type = 'target') AS targets,
  (SELECT count(*) FROM trial_entity_links) AS trial_entity_links,
  (SELECT count(*) FROM entity_relations) AS entity_relations,
  (SELECT count(*) FROM publication_entity_links) AS publication_entity_links,
  (SELECT count(*) FROM trial_embeddings) AS trial_embeddings
"""

COVERAGE_SQL = """
SELECT
  count(*) AS trials,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM trial_entity_links l
    WHERE l.nct_id = t.nct_id AND l.role = 'condition')) AS with_condition_entity,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM trial_entity_links l
    WHERE l.nct_id = t.nct_id AND l.role = 'intervention')) AS with_intervention_entity,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM trial_entity_links l
    WHERE l.nct_id = t.nct_id)) AS with_any_entity,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM trial_references r
    WHERE r.nct_id = t.nct_id AND r.pmid IS NOT NULL)) AS with_pubmed_reference,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM trial_references r
    JOIN publications p ON p.pmid = r.pmid WHERE r.nct_id = t.nct_id)) AS with_stored_publication,
  count(*) FILTER (WHERE has_results) AS with_results
FROM trials t
"""

DISTRIBUTIONS: dict[str, str] = {
    "phase_distribution": (
        "SELECT coalesce(nullif(array_to_string(phases, '/'), ''), 'NONE'), count(*), NULL "
        "FROM trials GROUP BY 1 ORDER BY 2 DESC"
    ),
    "status_distribution": (
        "SELECT overall_status, count(*), NULL FROM trials GROUP BY 1 ORDER BY 2 DESC"
    ),
    "study_type_distribution": (
        "SELECT coalesce(study_type, 'UNKNOWN'), count(*), NULL FROM trials "
        "GROUP BY 1 ORDER BY 2 DESC"
    ),
    "start_year_distribution": (
        "SELECT extract(year FROM start_date)::int, count(*), NULL FROM trials "
        "WHERE start_date IS NOT NULL GROUP BY 1 ORDER BY 1"
    ),
    "enrollment_distribution": """
        SELECT b, count(*), NULL FROM (
          SELECT CASE
            WHEN enrollment_count IS NULL THEN 'unknown'
            WHEN enrollment_count < 50 THEN '<50'
            WHEN enrollment_count < 100 THEN '50-99'
            WHEN enrollment_count < 250 THEN '100-249'
            WHEN enrollment_count < 500 THEN '250-499'
            WHEN enrollment_count < 1000 THEN '500-999'
            ELSE '1000+' END AS b,
          CASE WHEN enrollment_count IS NULL THEN 9 ELSE
            width_bucket(enrollment_count, ARRAY[50, 100, 250, 500, 1000]) END AS o
          FROM trials) x
        GROUP BY b, o ORDER BY o""",
    "top_conditions": (
        "SELECT term, count(*), NULL FROM trial_mesh_terms "
        "WHERE kind = 'condition' AND NOT is_ancestor GROUP BY term ORDER BY 2 DESC, term LIMIT :n"
    ),
    "top_countries": (
        "SELECT c, count(*), NULL FROM trials, unnest(countries) c "
        "GROUP BY c ORDER BY 2 DESC, c LIMIT :n"
    ),
    "top_sponsors": (
        "SELECT o.name, count(*), NULL FROM trials t JOIN organizations o ON o.id = t.lead_sponsor_id "
        "GROUP BY o.name ORDER BY 2 DESC, o.name LIMIT :n"
    ),
    "top_drugs": """
        SELECT e.name, count(DISTINCT l.nct_id), 'drug:' || e.canonical_id
        FROM trial_entity_links l JOIN entities e ON e.id = l.entity_id
        WHERE e.entity_type = 'drug' GROUP BY e.id ORDER BY 2 DESC, e.name LIMIT :n""",
    "top_targets": """
        SELECT e.name, count(DISTINCT x.nct_id), 'target:' || e.canonical_id
        FROM entities e JOIN (
          SELECT l.entity_id AS target_id, l.nct_id FROM trial_entity_links l
          UNION
          SELECT r.object_id, l.nct_id FROM entity_relations r
          JOIN trial_entity_links l ON l.entity_id = r.subject_id
          WHERE r.predicate = 'targets'
        ) x ON x.target_id = e.id
        WHERE e.entity_type = 'target' GROUP BY e.id ORDER BY 2 DESC, e.name LIMIT :n""",
    "link_methods": (
        "SELECT role || ' · ' || method, count(*), NULL FROM trial_entity_links "
        "GROUP BY role, method ORDER BY 2 DESC"
    ),
}

GRAPH_EDGES_SQL = (
    "SELECT predicate || CASE WHEN inferred THEN '*' ELSE '' END, count(*), NULL "
    "FROM graph_edges GROUP BY predicate, inferred ORDER BY 2 DESC"
)

SOURCES_SQL = """
SELECT s.key, s.name, s.license,
  max(r.finished_at) FILTER (WHERE r.status = 'succeeded') AS last_success,
  count(r.id) AS runs
FROM data_sources s LEFT JOIN ingestion_runs r ON r.source_id = s.id
GROUP BY s.id ORDER BY s.id
"""


def _buckets(db: Session, sql: str) -> list[Bucket]:
    rows = db.execute(text(sql), {"n": TOP_N} if ":n" in sql else {})
    return [Bucket(key=str(k), count=int(c), ref=r) for k, c, r in rows]


FINGERPRINT_SQL = """
SELECT coalesce(sum(n_tup_ins + n_tup_upd + n_tup_del), 0)::text || '/' || count(*)
FROM pg_stat_user_tables
"""

_cache: dict[str, Statistics] = {}
_lock = threading.Lock()


def write_fingerprint(db: Session) -> str:
    return str(db.execute(text(FINGERPRINT_SQL)).scalar_one())


@router.get("/statistics", response_model=Statistics)
def statistics(db: Session = Depends(get_db)) -> Statistics:
    key = write_fingerprint(db)
    with _lock:  # one computation at a time; concurrent requests wait for its result
        hit = _cache.get(key)
        if hit is None:
            hit = compute_statistics(db)
            _cache.clear()
            _cache[key] = hit
    return hit


def compute_statistics(db: Session) -> Statistics:
    counts = {k: int(v) for k, v in db.execute(text(COUNTS_SQL)).one()._mapping.items()}
    graph_present = db.execute(text("SELECT to_regclass('graph_edges') IS NOT NULL")).scalar()
    graph_edges = _buckets(db, GRAPH_EDGES_SQL) if graph_present else []
    counts["graph_edges"] = sum(b.count for b in graph_edges)
    dists: dict[str, Any] = {name: _buckets(db, sql) for name, sql in DISTRIBUTIONS.items()}
    return Statistics(
        generated_at=datetime.now(UTC),
        counts=counts,
        coverage=Coverage(**db.execute(text(COVERAGE_SQL)).one()._mapping),
        graph_edges=graph_edges,
        sources=[SourceStatus(**r._mapping) for r in db.execute(text(SOURCES_SQL))],
        **dists,
    )
