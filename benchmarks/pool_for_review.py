"""List pooled top-k results that the rule-based judgments grade 0, for blind manual review.

System identities are not shown: reviewers see only query + trial fields, in NCT-id order.
    cd backend && uv run python ../benchmarks/pool_for_review.py --split dev
"""

import argparse
import json
from pathlib import Path

from sqlalchemy import text

from app.core.db import session_scope

HERE = Path(__file__).parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    ap.add_argument("--k", type=int, default=10)
    args = ap.parse_args()
    queries = {
        q["id"]: q for q in json.loads((HERE / "eval" / "queries.json").read_text())["queries"]
    }
    qrels = json.loads((HERE / "eval" / "qrels.json").read_text())["qrels"]
    results = json.loads((HERE / "results" / f"eval-{args.split}.json").read_text())["results"]
    pool: dict[str, set[str]] = {}
    for sysres in results.values():
        for qid, ranked in sysres["rankings"].items():
            pool.setdefault(qid, set()).update(ranked[: args.k])
    with session_scope() as s:
        for qid in sorted(pool):
            unjudged = sorted(d for d in pool[qid] if qrels.get(qid, {}).get(d, 0) == 0)
            if not unjudged:
                continue
            print(
                f"\n### {qid}: {queries[qid]['query']}  ({len(unjudged)} of {len(pool[qid])} pooled graded 0)"
            )
            rows = s.execute(
                text(
                    "SELECT t.nct_id, t.brief_title, array_to_string(t.condition_names, '; '), "
                    "array_to_string(t.phases, '/'), t.overall_status, "
                    "(SELECT string_agg(i.name, '; ') FROM trial_interventions i WHERE i.nct_id = t.nct_id) "
                    "FROM trials t WHERE t.nct_id = ANY(:ids) ORDER BY t.nct_id"
                ),
                {"ids": unjudged},
            )
            for nct, title, conds, phases, status, ivs in rows:
                print(
                    f"- {nct} | {title[:110]} | C: {conds[:90]} | I: {(ivs or '')[:90]} | {phases} {status}"
                )


if __name__ == "__main__":
    main()
