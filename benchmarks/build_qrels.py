"""Build graded relevance judgments (qrels) for the current corpus.

    cd backend && uv run python ../benchmarks/build_qrels.py

Writes benchmarks/eval/qrels.json: {"corpus_trials": N, "qrels": {query_id: {nct_id: grade}}}
after applying benchmarks/eval/overrides.json (manual review decisions with rationale).
"""

import argparse
import json
from pathlib import Path

from sqlalchemy import func, select

from app.core.db import session_scope
from app.evaluation.judgments import apply_overrides, judge, load_docs
from app.models import Trial

EVAL = Path(__file__).parent / "eval"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", dest="query_set", default="v1", choices=["v1", "v2"])
    ap.add_argument(
        "--qrels",
        default="qrels.json",
        help="labels file in the query-set folder; qrels-*.json files are git-ignored (regenerable)",
    )
    args = ap.parse_args()
    base = EVAL if args.query_set == "v1" else EVAL / "v2"
    queries = json.loads((base / "queries.json").read_text())["queries"]
    overrides_path = base / "overrides.json"
    overrides = (
        json.loads(overrides_path.read_text())["overrides"] if overrides_path.exists() else []
    )
    with session_scope() as s:
        docs = load_docs(s)
        n = s.execute(select(func.count()).select_from(Trial)).scalar_one()
    qrels = {q["id"]: judge(docs, q) for q in queries}
    applied = apply_overrides(qrels, overrides)
    out = {
        "corpus_trials": n,
        "overrides_applied": applied,
        "qrels": {k: dict(sorted(v.items())) for k, v in qrels.items()},
    }
    (base / args.qrels).write_text(json.dumps(out, indent=1) + "\n")
    for q in queries:
        rel = qrels[q["id"]]
        print(
            f"{q['id']} {q['split']:4} {q['category']:24} rel2={sum(v == 2 for v in rel.values()):5} "
            f"rel1={sum(v == 1 for v in rel.values()):5}  {q['query']}"
        )


if __name__ == "__main__":
    main()
