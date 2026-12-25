"""Rebuild the derived knowledge graph from the source tables (docs/adr/0006).

The whole rebuild is one transaction: readers see the previous graph until it commits.
Every statement is INSERT ... SELECT, so no rows travel through Python.
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import GraphBuild

log = logging.getLogger(__name__)

BUILD_LOCK_KEY = 7_007_007  # pg advisory lock: one graph build at a time

ENTITY_KEY = "{a}.entity_type || ':' || {a}.canonical_id"

INSERT_EDGE = """
INSERT INTO graph_edges (src, src_type, predicate, dst, dst_type, inferred, confidence, weight,
                         source_key, source_release, method, provenance, evidence, attributes,
                         build_id)
"""

NODES_SQL = [
    (
        "trial",
        """
        INSERT INTO graph_nodes (key, node_type, label, attributes, degree, degree_all, build_id)
        SELECT 'trial:' || t.nct_id, 'trial', t.brief_title,
               jsonb_strip_nulls(jsonb_build_object(
                   'nct_id', t.nct_id, 'phases', to_jsonb(t.phases),
                   'overall_status', t.overall_status, 'study_type', t.study_type,
                   'start_year', extract(year FROM t.start_date)::int,
                   'enrollment', t.enrollment_count)),
               0, 0, :b
        FROM trials t
        """,
    ),
    (
        "entity",
        f"""
        INSERT INTO graph_nodes (key, node_type, label, attributes, degree, degree_all, build_id)
        SELECT {ENTITY_KEY.format(a="e")}, e.entity_type, e.name,
               e.attributes || jsonb_strip_nulls(jsonb_build_object(
                   'canonical_id', e.canonical_id, 'source', ds.key,
                   'source_release', e.source_release)),
               0, 0, :b
        FROM entities e JOIN data_sources ds ON ds.id = e.source_id
        """,
    ),
    (
        "publication",
        """
        INSERT INTO graph_nodes (key, node_type, label, attributes, degree, degree_all, build_id)
        SELECT 'publication:' || p.pmid, 'publication', p.title,
               jsonb_strip_nulls(jsonb_build_object(
                   'pmid', p.pmid, 'pub_year', p.pub_year, 'journal', p.journal, 'doi', p.doi)),
               0, 0, :b
        FROM publications p
        """,
    ),
]

EDGES_SQL = [
    (
        "trial_entity",
        INSERT_EDGE
        + f"""
        SELECT 'trial:' || l.nct_id, 'trial',
               CASE l.role WHEN 'condition' THEN 'studies'
                           WHEN 'intervention' THEN 'tests' ELSE 'mentions' END,
               {ENTITY_KEY.format(a="e")}, e.entity_type, false, l.confidence, NULL,
               'ctgov', NULL, l.method,
               jsonb_strip_nulls(jsonb_build_object(
                   'source_field', l.source_field, 'source_value', l.source_value,
                   'ingestion_run_id', l.ingestion_run_id,
                   'resolved_against', ds.key, 'resolver_release', e.source_release)),
               '[]'::jsonb, jsonb_build_object('role', l.role), :b
        FROM trial_entity_links l
        JOIN entities e ON e.id = l.entity_id
        JOIN data_sources ds ON ds.id = e.source_id
        """,
    ),
    (
        "cites",
        INSERT_EDGE
        + """
        SELECT 'trial:' || r.nct_id, 'trial', 'cites', 'publication:' || r.pmid, 'publication',
               false, 1.0, NULL, 'ctgov', NULL, 'registry_reference',
               jsonb_strip_nulls(jsonb_build_object(
                   'source_field', 'referencesModule.references',
                   'source_value', r.pmid::text)),
               '[]'::jsonb,
               jsonb_strip_nulls(jsonb_build_object(
                   'reference_type', r.reference_type,
                   'listed_in_pubmed_databank', r.nct_id = ANY(p.databank_nct_ids))),
               :b
        FROM trial_references r JOIN publications p ON p.pmid = r.pmid
        """,
    ),
    (
        "about",
        INSERT_EDGE
        + f"""
        SELECT 'publication:' || pl.pmid, 'publication', 'about',
               {ENTITY_KEY.format(a="e")}, e.entity_type, false, 1.0, NULL,
               'pubmed', NULL, 'mesh_xref',
               jsonb_strip_nulls(jsonb_build_object(
                   'source_field', 'MeshHeadingList', 'source_value', 'MESH:' || pl.mesh_ui,
                   'ingestion_run_id', p.ingestion_run_id)),
               '[]'::jsonb, jsonb_build_object('major_topic', pl.major_topic), :b
        FROM publication_entity_links pl
        JOIN publications p ON p.pmid = pl.pmid
        JOIN entities e ON e.id = pl.entity_id
        """,
    ),
    (
        "relations",
        INSERT_EDGE
        + f"""
        SELECT {ENTITY_KEY.format(a="s")}, s.entity_type, r.predicate,
               {ENTITY_KEY.format(a="o")}, o.entity_type, false, 1.0,
               CASE WHEN r.predicate = 'associated_with'
                    THEN (r.attributes ->> 'score')::float END,
               ds.key, r.source_release,
               CASE r.predicate WHEN 'targets' THEN 'chembl_mechanism'
                                ELSE 'ot_association' END,
               jsonb_build_object('ingestion_run_id', r.ingestion_run_id),
               -- the source repeats ids inside one reference; keep each once
               coalesce((
                   SELECT jsonb_agg(jsonb_strip_nulls(jsonb_build_object(
                       'source', ev ->> 'source',
                       'ids', (SELECT jsonb_agg(DISTINCT i)
                               FROM jsonb_array_elements_text(ev -> 'ids') i),
                       'urls', (SELECT jsonb_agg(DISTINCT u)
                                FROM jsonb_array_elements_text(ev -> 'urls') u))))
                   FROM jsonb_array_elements(r.evidence) ev), '[]'::jsonb),
               r.attributes, :b
        FROM entity_relations r
        JOIN entities s ON s.id = r.subject_id
        JOIN entities o ON o.id = r.object_id
        JOIN data_sources ds ON ds.id = r.source_id
        """,
    ),
    (
        "investigated_for",
        INSERT_EDGE
        + f"""
        SELECT {ENTITY_KEY.format(a="d")}, 'drug', 'investigated_for',
               {ENTITY_KEY.format(a="x")}, 'disease', true,
               max(least(a.confidence, b.confidence)), count(DISTINCT a.nct_id),
               'trialgraph', NULL, 'co_registered_in_trial',
               jsonb_build_object('rule',
                   'at least one trial lists the drug as an intervention and the disease '
                   'as a condition; this is a registry fact, not evidence of efficacy'),
               to_jsonb((array_agg(DISTINCT a.nct_id ORDER BY a.nct_id))[1:50]),
               jsonb_build_object('trial_count', count(DISTINCT a.nct_id)),
               :b
        FROM trial_entity_links a
        JOIN trial_entity_links b ON b.nct_id = a.nct_id AND b.role = 'condition'
        JOIN entities d ON d.id = a.entity_id AND d.entity_type = 'drug'
        JOIN entities x ON x.id = b.entity_id AND x.entity_type = 'disease'
        WHERE a.role = 'intervention'
        GROUP BY d.entity_type, d.canonical_id, x.entity_type, x.canonical_id
        """,
    ),
]

DEGREE_SQL = """
UPDATE graph_nodes n SET degree = c.direct, degree_all = c.total
FROM (
    SELECT k, count(*) FILTER (WHERE NOT inferred) AS direct, count(*) AS total
    FROM (SELECT src AS k, inferred FROM graph_edges
          UNION ALL SELECT dst, inferred FROM graph_edges) u
    GROUP BY k
) c
WHERE n.key = c.k
"""

# Role/type combinations that must never occur; a non-zero count fails the build.
CHECKS = {
    "edge_type_mismatch": """
        SELECT count(*) FROM graph_edges WHERE NOT (
            (predicate = 'studies' AND src_type = 'trial' AND dst_type = 'disease') OR
            (predicate = 'tests' AND src_type = 'trial' AND dst_type = 'drug') OR
            (predicate = 'mentions' AND src_type = 'trial' AND dst_type = 'target') OR
            (predicate = 'cites' AND src_type = 'trial' AND dst_type = 'publication') OR
            (predicate = 'about' AND src_type = 'publication') OR
            (predicate = 'targets' AND src_type = 'drug' AND dst_type = 'target') OR
            (predicate = 'associated_with' AND src_type = 'target' AND dst_type = 'disease') OR
            (predicate = 'investigated_for' AND src_type = 'drug' AND dst_type = 'disease'))
    """,
    "inferred_flag_mismatch": """
        SELECT count(*) FROM graph_edges
        WHERE inferred <> (predicate = 'investigated_for')
    """,
    "confidence_out_of_range": """
        SELECT count(*) FROM graph_edges WHERE NOT (confidence > 0 AND confidence <= 1)
    """,
}


@dataclass
class GraphBuildResult:
    build_id: int
    nodes: dict[str, int] = field(default_factory=dict)
    edges: dict[str, int] = field(default_factory=dict)
    inferred_edges: int = 0
    isolated_nodes: dict[str, int] = field(default_factory=dict)
    timings_s: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "nodes": self.nodes,
            "edges": self.edges,
            "inferred_edges": self.inferred_edges,
            "isolated_nodes": self.isolated_nodes,
            "timings_s": self.timings_s,
        }


class GraphBuildError(RuntimeError):
    pass


def build_graph(session: Session) -> GraphBuildResult:
    """Replace the graph with one derived from the current source tables."""
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    locked = session.execute(
        text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": BUILD_LOCK_KEY}
    ).scalar_one()
    if not locked:
        raise GraphBuildError("another graph build is running")

    build = GraphBuild(status="running", started_at=started, stats={})
    session.add(build)
    session.flush()
    result = GraphBuildResult(build_id=build.id)
    params = {"b": build.id}

    def timed(name: str, sql: str) -> int:
        t = time.perf_counter()
        n = session.execute(text(sql), params).rowcount  # type: ignore[attr-defined]
        result.timings_s[name] = round(time.perf_counter() - t, 3)
        return int(n)

    timed("clear_edges", "DELETE FROM graph_edges")
    timed("clear_nodes", "DELETE FROM graph_nodes")
    for name, sql in NODES_SQL:
        timed(f"nodes_{name}", sql)
    for name, sql in EDGES_SQL:
        timed(f"edges_{name}", sql)
    timed("degrees", DEGREE_SQL)

    for check, sql in CHECKS.items():
        bad = session.execute(text(sql)).scalar_one()
        if bad:
            raise GraphBuildError(f"graph check {check} failed for {bad} edges")

    for t, n in session.execute(
        text("SELECT node_type, count(*) FROM graph_nodes GROUP BY 1 ORDER BY 1")
    ):
        result.nodes[t] = int(n)
    for t, n in session.execute(
        text("SELECT node_type, count(*) FROM graph_nodes WHERE degree_all = 0 GROUP BY 1")
    ):
        result.isolated_nodes[t] = int(n)
    for p, n in session.execute(
        text("SELECT predicate, count(*) FROM graph_edges GROUP BY 1 ORDER BY 1")
    ):
        result.edges[p] = int(n)
    result.inferred_edges = int(
        session.execute(text("SELECT count(*) FROM graph_edges WHERE inferred")).scalar_one()
    )
    result.timings_s["total"] = round(time.perf_counter() - t0, 3)

    build.status = "succeeded"
    build.finished_at = datetime.now(UTC)
    build.stats = result.as_dict()
    session.commit()
    log.info("graph build finished", extra={"fields": {"build_id": build.id, **build.stats}})
    return result


def record_failed_build(session: Session, exc: BaseException) -> None:
    """The build transaction rolled back; keep a record of the attempt."""
    session.rollback()
    now = datetime.now(UTC)
    session.add(
        GraphBuild(status="failed", started_at=now, finished_at=now, stats={}, error=str(exc))
    )
    session.commit()


def analyze_graph(session: Session) -> None:
    """Refresh planner statistics after a rebuild (outside the build transaction)."""
    session.execute(text("ANALYZE graph_nodes"))
    session.execute(text("ANALYZE graph_edges"))
    session.commit()
