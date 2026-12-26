"""Seeded random sample of trial-entity links per method, for a manual precision audit.

    cd backend && uv run python ../benchmarks/audit_links.py --per-method 25 > ../.local/audit.txt

Each line shows the exact trial value that was resolved and the entity it became. A reviewer
marks each line correct or incorrect; results go to docs/ENTITY_LINK_AUDIT.md with the seed,
so the same sample can be re-drawn.
"""

import argparse

from sqlalchemy import text

from app.core.db import session_scope


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-method", type=int, default=25)
    ap.add_argument("--seed", type=float, default=0.42)
    ap.add_argument(
        "--method", action="append", help="only these link methods (repeatable); default all"
    )
    args = ap.parse_args()
    with session_scope() as s:
        s.execute(text("SELECT setseed(:x)"), {"x": args.seed})
        rows = s.execute(
            text("""
            WITH ranked AS (
              SELECT l.*, e.entity_type, e.canonical_id, e.name,
                     row_number() OVER (PARTITION BY l.role, l.method ORDER BY random()) AS rn
              FROM trial_entity_links l JOIN entities e ON e.id = l.entity_id
              ORDER BY l.id)
            SELECT r.role, r.method, r.nct_id, r.source_value, r.canonical_id, r.name,
                   t.brief_title
            FROM ranked r JOIN trials t USING (nct_id)
            WHERE rn <= :n AND (CAST(:m AS text[]) IS NULL OR r.method = ANY(:m))
            ORDER BY r.role, r.method, r.nct_id"""),
            {"n": args.per_method, "m": args.method},
        ).all()
    current = None
    for r in rows:
        if (r.role, r.method) != current:
            current = (r.role, r.method)
            print(f"\n### {r.role} / {r.method}")
        print(
            f"- {r.nct_id} | value: {r.source_value[:80]} -> {r.canonical_id} {r.name[:50]}"
            f" | title: {r.brief_title[:90]}"
        )


if __name__ == "__main__":
    main()
