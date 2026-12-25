"""Dev-split-only fusion experiments: RRF k, retriever weights, chunk aggregation.

    cd backend && uv run python ../benchmarks/tune_fusion.py --model minilm
Never run on the held-out split: choices made here must not see test queries.
"""

import argparse
import json
import statistics
from pathlib import Path

from app.core.db import session_scope
from app.evaluation.metrics import ndcg_at_k, precision_at_k
from app.search.engine import known_countries, merge_filters, run_lexical
from app.search.filters import SearchFilters
from app.search.hybrid import rrf_fuse
from app.search.query_parser import parse_query
from app.search.semantic import semantic_search

HERE = Path(__file__).parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="minilm")
    args = ap.parse_args()
    queries = [
        q
        for q in json.loads((HERE / "eval" / "queries.json").read_text())["queries"]
        if q["split"] == "dev"
    ]
    qrels = json.loads((HERE / "eval" / "qrels.json").read_text())["qrels"]
    lists: dict[str, dict[str, list[str]]] = {}
    with session_scope() as s:
        countries = known_countries(s)
        for q in queries:
            p = parse_query(q["query"], countries)
            f, _ = merge_filters(SearchFilters(), p)
            lex, _, _ = run_lexical(s, p.text, f, 200)
            sem = semantic_search(s, p.text, f, 200, model=args.model)
            head = semantic_search(s, p.text, f, 200, model=args.model, head_only=True)
            lists[q["id"]] = {
                "lex": [i.nct_id for i in lex],
                "sem": [h.nct_id for h in sem],
                "head": [h.nct_id for h in head],
            }
            s.rollback()

    def evaluate(fn) -> tuple[float, float]:  # type: ignore[no-untyped-def]
        p10, nd = [], []
        for q in queries:
            ranked = fn(lists[q["id"]])
            rel = qrels[q["id"]]
            p10.append(precision_at_k(ranked, rel, 10))
            nd.append(ndcg_at_k(ranked, rel, 10) or 0.0)
        return round(statistics.fmean(p10), 4), round(statistics.fmean(nd), 4)

    print("semantic max-over-chunks  P@10, nDCG@10:", evaluate(lambda L: L["sem"]))
    print("semantic head-only        P@10, nDCG@10:", evaluate(lambda L: L["head"]))
    for k in (10, 30, 60, 100):
        for w in (0.5, 1.0, 1.5):
            res = evaluate(
                lambda L, k=k, w=w: [
                    d
                    for d, _ in rrf_fuse(
                        {"lexical": L["lex"], "semantic": L["sem"]}, k=k, weights={"semantic": w}
                    )
                ]
            )
            print(f"rrf k={k:3} semantic_weight={w}: P@10, nDCG@10 = {res}")


if __name__ == "__main__":
    main()
