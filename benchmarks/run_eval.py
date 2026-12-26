"""Retrieval-quality evaluation of every retrieval configuration on the judged query set.

    cd backend && uv run python ../benchmarks/run_eval.py --systems all --split dev
    cd backend && uv run python ../benchmarks/run_eval.py --set v2 --split dev

Systems are run in-process through the same ``search()`` used by the API (query parsing,
filters, fusion), so what is measured is what users get. Per-query rankings are saved so
results can be inspected and pooled for manual review.
"""

import argparse
import json
import platform
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text

from app.core.db import session_scope
from app.evaluation.metrics import (
    capped_recall_at_k,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.search.engine import ENTITY_WEIGHT, search
from app.search.filters import SearchFilters

HERE = Path(__file__).parent

SYSTEMS: dict[str, dict] = {
    "lexical_naive": {"kind": "naive"},
    "lexical": {"mode": "lexical"},
    "semantic_minilm": {"mode": "semantic", "model": "minilm"},
    "semantic_bge_small": {"mode": "semantic", "model": "bge-small"},
    "semantic_pubmedbert": {"mode": "semantic", "model": "pubmedbert"},
    "hybrid_minilm": {"mode": "hybrid", "model": "minilm"},
    "hybrid_bge_small": {"mode": "hybrid", "model": "bge-small"},
    "hybrid_pubmedbert": {"mode": "hybrid", "model": "pubmedbert"},
    # M7: entity-aware ranking (recognized query entities + graph expansion for genes)
    "lexical+ent": {"mode": "lexical", "entities": True},
    "lexical+ent_direct": {"mode": "lexical", "entities": True, "entity_graph": False},
    "hybrid_minilm+ent": {"mode": "hybrid", "model": "minilm", "entities": True},
    "hybrid_bge_small+ent": {"mode": "hybrid", "model": "bge-small", "entities": True},
}
QUERY_SETS = {"v1": HERE / "eval", "v2": HERE / "eval" / "v2"}


def results_path(query_set: str, split: str) -> Path:
    return (
        HERE
        / "results"
        / (f"eval-{split}.json" if query_set == "v1" else f"eval-{query_set}-{split}.json")
    )


def naive_lexical(session, q: str, k: int) -> list[str]:  # type: ignore[no-untyped-def]
    """Baseline: stock PostgreSQL FTS (AND semantics, ts_rank without IDF), no parsing."""
    return list(
        session.execute(
            text(
                "SELECT nct_id FROM trials WHERE search_vector @@ websearch_to_tsquery('english', :q) "
                "ORDER BY ts_rank(search_vector, websearch_to_tsquery('english', :q)) DESC, nct_id "
                "LIMIT :k"
            ),
            {"q": q, "k": k},
        ).scalars()
    )


def run_system(name: str, cfg: dict, queries: list[dict], k: int) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with session_scope() as s:
        for q in queries:
            t0 = time.perf_counter()
            if cfg.get("kind") == "naive":
                ranked = naive_lexical(s, q["query"], k)
            else:
                resp = search(
                    s,
                    q["query"],
                    SearchFilters(),
                    mode=cfg["mode"],
                    page=1,
                    page_size=k,
                    parse=True,
                    with_facets=False,
                    model=cfg.get("model"),
                    entities=cfg.get("entities", False),
                    entity_weight=cfg.get("entity_weight", ENTITY_WEIGHT),
                    entity_graph=cfg.get("entity_graph", True),
                )
                ranked = [r.trial.nct_id for r in resp.results]
            out[q["id"]] = {"ranked": ranked, "ms": (time.perf_counter() - t0) * 1000}
            s.rollback()  # end the transaction (SET LOCAL hnsw.*), keep runs independent
    return out


def score(runs: dict[str, dict], queries: list[dict], qrels: dict[str, dict[str, int]]) -> dict:
    per_query = {}
    for q in queries:
        ranked, rel = runs[q["id"]]["ranked"], qrels.get(q["id"], {})
        per_query[q["id"]] = {
            "p5": precision_at_k(ranked, rel, 5),
            "p10": precision_at_k(ranked, rel, 10),
            "r10": recall_at_k(ranked, rel, 10),
            "r10_capped": capped_recall_at_k(ranked, rel, 10),
            "mrr": reciprocal_rank(ranked, rel),
            "ndcg10": ndcg_at_k(ranked, rel, 10),
            "ms": runs[q["id"]]["ms"],
        }

    def mean(metric: str, ids: list[str]) -> float | None:
        vals = [per_query[i][metric] for i in ids if per_query[i][metric] is not None]
        return round(statistics.fmean(vals), 4) if vals else None

    ids = [q["id"] for q in queries]
    lat = sorted(per_query[i]["ms"] for i in ids)
    summary = {m: mean(m, ids) for m in ("p5", "p10", "r10", "r10_capped", "mrr", "ndcg10")}
    summary["p50_ms"] = round(lat[len(lat) // 2], 1)
    summary["p95_ms"] = round(lat[min(len(lat) - 1, int(0.95 * len(lat)))], 1)
    by_cat: dict[str, dict] = {}
    for cat in sorted({q["category"] for q in queries}):
        cids = [q["id"] for q in queries if q["category"] == cat]
        by_cat[cat] = {m: mean(m, cids) for m in ("p10", "ndcg10", "mrr")}
    return {"summary": summary, "by_category": by_cat, "per_query": per_query}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", default="all")
    ap.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--warmup", action="store_true", help="run each system once before timing")
    ap.add_argument("--out", default=None)
    ap.add_argument("--quiet", action="store_true", help="do not print metrics (blind pooling)")
    ap.add_argument("--set", dest="query_set", default="v1", choices=sorted(QUERY_SETS))
    ap.add_argument(
        "--qrels",
        default="qrels.json",
        help="labels file in the query-set folder; qrels-*.json files are git-ignored (regenerable)",
    )
    ap.add_argument(
        "--entity-weight", type=float, default=None, help="override for +ent systems (dev only)"
    )
    args = ap.parse_args()
    if args.entity_weight is not None and args.split != "dev":
        ap.error("--entity-weight is a tuning knob: dev split only")
    EVAL = QUERY_SETS[args.query_set]

    qfile = json.loads((EVAL / "queries.json").read_text())
    queries = [q for q in qfile["queries"] if args.split == "all" or q["split"] == args.split]
    qrels_file = json.loads((EVAL / args.qrels).read_text())
    qrels = qrels_file["qrels"]
    names = list(SYSTEMS) if args.systems == "all" else args.systems.split(",")

    results = {}
    for name in names:
        if args.entity_weight is not None and SYSTEMS[name].get("entities"):
            SYSTEMS[name] = {**SYSTEMS[name], "entity_weight": args.entity_weight}
        if args.warmup:
            run_system(name, SYSTEMS[name], queries[:3], args.k)
        runs = run_system(name, SYSTEMS[name], queries, args.k)
        results[name] = {
            "config": SYSTEMS[name],
            **score(runs, queries, qrels),
            "rankings": {qid: r["ranked"] for qid, r in runs.items()},
        }
        if not args.quiet:
            print(f"{name:22} " + " ".join(f"{k}={v}" for k, v in results[name]["summary"].items()))

    meta = {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "split": args.split,
        "queries": len(queries),
        "k": args.k,
        "corpus_trials": qrels_file["corpus_trials"],
        "overrides_applied": qrels_file.get("overrides_applied", 0),
        "machine": platform.machine(),
        "platform": platform.platform(),
        "query_set_version": qfile["version"],
    }
    out = Path(args.out) if args.out else results_path(args.query_set, args.split)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"meta": meta, "results": results}, indent=1) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
