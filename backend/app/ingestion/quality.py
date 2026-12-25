"""Data-quality report over the normalized trial tables.

Each check is a single SQL aggregate so the report stays cheap at 100k+ trials. Results are
machine-readable (dict) and rendered to markdown by the CLI.
"""

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

CHECKS: dict[str, str] = {
    "trials": "SELECT count(*) FROM trials",
    "missing_brief_summary": "SELECT count(*) FROM trials WHERE brief_summary IS NULL",
    "missing_conditions": "SELECT count(*) FROM trials WHERE cardinality(condition_names) = 0",
    "interventional_missing_phase": (
        "SELECT count(*) FROM trials WHERE study_type = 'INTERVENTIONAL' AND cardinality(phases) = 0"
    ),
    "missing_start_date": "SELECT count(*) FROM trials WHERE start_date IS NULL",
    "completion_before_start": ("SELECT count(*) FROM trials WHERE completion_date < start_date"),
    "missing_enrollment": "SELECT count(*) FROM trials WHERE enrollment_count IS NULL",
    "zero_enrollment_actual": (
        "SELECT count(*) FROM trials WHERE enrollment_count = 0 AND enrollment_type = 'ACTUAL'"
    ),
    "no_locations": (
        "SELECT count(*) FROM trials t WHERE NOT EXISTS "
        "(SELECT 1 FROM trial_locations l WHERE l.nct_id = t.nct_id)"
    ),
    "locations": "SELECT count(*) FROM trial_locations",
    "locations_without_geo": "SELECT count(*) FROM trial_locations WHERE lat IS NULL",
    "no_condition_mesh": (
        "SELECT count(*) FROM trials t WHERE NOT EXISTS (SELECT 1 FROM trial_mesh_terms m "
        "WHERE m.nct_id = t.nct_id AND m.kind = 'condition' AND NOT m.is_ancestor)"
    ),
    "empty_search_vector": "SELECT count(*) FROM trials WHERE search_vector IS NULL",
    # Same normalized title under different NCT ids: candidate duplicate registrations
    # (reported for review, never auto-merged: re-registrations are legitimate records).
    "possible_duplicate_titles": (
        "SELECT count(*) FROM (SELECT lower(brief_title) FROM trials GROUP BY 1 "
        "HAVING count(*) > 1) d"
    ),
    "raw_records_missing": (
        "SELECT count(*) FROM trials t WHERE NOT EXISTS "
        "(SELECT 1 FROM trial_source_records r WHERE r.nct_id = t.nct_id)"
    ),
    "hash_mismatch_raw_vs_trial": (
        "SELECT count(*) FROM trials t JOIN trial_source_records r USING (nct_id) "
        "WHERE r.content_hash <> t.content_hash"
    ),
}

DISTRIBUTIONS: dict[str, str] = {
    "overall_status": "SELECT overall_status, count(*) FROM trials GROUP BY 1 ORDER BY 2 DESC",
    "study_type": "SELECT coalesce(study_type, 'UNKNOWN'), count(*) FROM trials GROUP BY 1 ORDER BY 2 DESC",
    "phase": (
        "SELECT coalesce(array_to_string(phases, '/'), ''), count(*) FROM trials GROUP BY 1 ORDER BY 2 DESC"
    ),
}


def quality_report(session: Session) -> dict[str, Any]:
    checks = {name: session.execute(text(sql)).scalar_one() for name, sql in CHECKS.items()}
    # Percentages are relative to trials, except location-level checks (relative to locations).
    denominators = {"locations": checks["locations"], "locations_without_geo": checks["locations"]}
    report: dict[str, Any] = {
        "checks": {
            k: {"count": v, "pct": round(100 * v / (denominators.get(k, checks["trials"]) or 1), 2)}
            for k, v in checks.items()
        },
        "distributions": {
            name: {str(k) or "(none)": v for k, v in session.execute(text(sql))}
            for name, sql in DISTRIBUTIONS.items()
        },
        "last_runs": [
            dict(r._mapping)
            for r in session.execute(
                text(
                    "SELECT r.id, s.key AS source, r.mode, r.status, r.started_at, r.finished_at, "
                    "r.watermark, r.stats->>'received' AS received, r.stats->>'inserted' AS inserted, "
                    "r.stats->>'updated' AS updated, r.stats->>'unchanged' AS unchanged, "
                    "r.stats->>'rejected' AS rejected FROM ingestion_runs r JOIN data_sources s "
                    "ON s.id = r.source_id ORDER BY r.id DESC LIMIT 5"
                )
            )
        ],
    }
    return report


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Data quality report",
        "",
        "Percentages are of trials, except location checks (of locations).",
        "",
        "| check | count | % |",
        "|---|---:|---:|",
    ]
    for k, v in report["checks"].items():
        lines.append(f"| {k} | {v['count']} | {v['pct']} |")
    for name, dist in report["distributions"].items():
        lines += ["", f"## {name}", "", "| value | trials |", "|---|---:|"]
        lines += [f"| {k} | {v} |" for k, v in dist.items()]
    lines += [
        "",
        "## Recent ingestion runs",
        "",
        "| id | source | mode | status | received | inserted | updated | unchanged | rejected |",
        "|---|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in report["last_runs"]:
        lines.append(
            f"| {r['id']} | {r['source']} | {r['mode']} | {r['status']} | {r['received']} "
            f"| {r['inserted']} | {r['updated']} | {r['unchanged']} | {r['rejected']} |"
        )
    return "\n".join(lines) + "\n"
