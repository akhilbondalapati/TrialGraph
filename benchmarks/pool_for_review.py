"""List pooled top-k results that the rule-based judgments grade 0, for blind manual review.

System identities are not shown: reviewers see only query + trial fields, in NCT-id order.
Pairs that already have an override (any grade, including a recorded 0) are not listed again.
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
    ap.add_argument("--set", dest="query_set", default="v1", choices=["v1", "v2"])
    ap.add_argument(
        "--qrels",
        default="qrels.json",
        help="labels file in the query-set folder; qrels-*.json files are git-ignored (regenerable)",
    )
    ap.add_argument("--results", default=None, help="results file (default: per set/split)")
    ap.add_argument("--also", nargs="*", help="more results files to pool")
    args = ap.parse_args()
    base = HERE / "eval" if args.query_set == "v1" else HERE / "eval" / "v2"
    queries = {q["id"]: q for q in json.loads((base / "queries.json").read_text())["queries"]}
    qrels = json.loads((base / args.qrels).read_text())["qrels"]
    name = f"eval-{args.split}.json" if args.query_set == "v1" else f"eval-v2-{args.split}.json"
    rpath = Path(args.results) if args.results else HERE / "results" / name
    results = json.loads(rpath.read_text())["results"]
    for extra in args.also or []:  # pool several result files (e.g. systems run at different times)
        results.update(json.loads(Path(extra).read_text())["results"])
    opath = base / "overrides.json"
    reviewed = {
        (o["query_id"], o["nct_id"])
        for o in (json.loads(opath.read_text())["overrides"] if opath.exists() else [])
    }
    pool: dict[str, set[str]] = {}
    for sysres in results.values():
        for qid, ranked in sysres["rankings"].items():
            pool.setdefault(qid, set()).update(ranked[: args.k])
    with session_scope() as s:
        for qid in sorted(pool):
            unjudged = sorted(
                d
                for d in pool[qid]
                if qrels.get(qid, {}).get(d, 0) == 0 and (qid, d) not in reviewed
            )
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
