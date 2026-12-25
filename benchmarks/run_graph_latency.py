"""Latency of the knowledge-graph and entity endpoints against a running TrialGraph API.

    cd backend && uv run python ../benchmarks/run_graph_latency.py --base-url http://localhost:8000

The workload is drawn from the graph itself with a fixed seed: N nodes of each entity type
and of trials (neighbours, subgraph), and N source/target pairs of three kinds (paths):
drug -> disease, target -> disease and trial -> trial. Nodes with no edges are excluded, but
hubs are not: they are what the fan-out limits exist for. Each request runs once cold
(first time in this process) and then ``--repeats - 1`` times warm.
"""

import argparse
import json
import platform
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
from sqlalchemy import text

from app.core.db import session_scope


def pct(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    return round(s[min(len(s) - 1, int(p * len(s)))], 1)


def summarize(v: list[float]) -> dict[str, float]:
    return {
        "n": len(v),
        "p50": pct(v, 0.5),
        "p95": pct(v, 0.95),
        "p99": pct(v, 0.99),
        "max": round(max(v), 1) if v else float("nan"),
        "mean": round(statistics.fmean(v), 1) if v else float("nan"),
    }


def sample(n: int, seed: float) -> dict[str, list]:
    with session_scope() as s:
        s.execute(text("SELECT setseed(:s)"), {"s": seed})

        def nodes(t: str) -> list[str]:
            return list(
                s.execute(
                    text(
                        "SELECT key FROM graph_nodes WHERE node_type = :t AND degree > 0 "
                        "ORDER BY random() LIMIT :n"
                    ),
                    {"t": t, "n": n},
                ).scalars()
            )

        out: dict[str, list] = {t: nodes(t) for t in ("disease", "drug", "target", "trial")}
        diseases = nodes("disease") + nodes("disease")
        out["pairs"] = (
            [("drug->disease", a, b) for a, b in zip(nodes("drug"), diseases[:n], strict=False)]
            + [
                ("target->disease", a, b)
                for a, b in zip(nodes("target"), diseases[n:], strict=False)
            ]
            + [("trial->trial", a, b) for a, b in zip(nodes("trial"), nodes("trial"), strict=False)]
        )
        out["entity_queries"] = list(
            s.execute(
                text("SELECT alias FROM entity_aliases ORDER BY random() LIMIT :n"),
                {"n": n},
            ).scalars()
        )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--n", type=int, default=30, help="nodes per type and pairs per kind")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--seed", type=float, default=0.42)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    w = sample(args.n, args.seed)
    c = httpx.Client(base_url=args.base_url, timeout=60)
    requests: list[tuple[str, str, dict]] = []
    for t in ("disease", "drug", "target", "trial"):
        for k in w[t]:
            requests.append(("neighbors", "/api/v1/graph/neighbors", {"node": k}))
            requests.append(("subgraph", "/api/v1/graph/subgraph", {"node": k}))
    for kind, a, b in w["pairs"]:
        requests.append((f"path {kind}", "/api/v1/graph/path", {"source": a, "target": b}))
    for q in w["entity_queries"]:
        requests.append(("entity search", "/api/v1/entities", {"q": q}))

    timings: dict[str, dict[str, list[float]]] = {}
    server: dict[str, list[float]] = {}
    outcomes: dict[str, dict[str, int]] = {}
    errors = 0
    for rep in range(args.repeats):
        for name, path, params in requests:
            t0 = time.perf_counter()
            r = c.get(path, params=params)
            dt = (time.perf_counter() - t0) * 1000
            if r.status_code != 200:
                errors += 1
                continue
            timings.setdefault(name, {"cold": [], "warm": []})[
                "cold" if rep == 0 else "warm"
            ].append(dt)
            st = r.headers.get("server-timing", "")
            if rep > 0 and "dur=" in st:
                server.setdefault(name, []).append(float(st.split("dur=")[1]))
            if rep == 0 and name.startswith("path"):
                j = r.json()
                o = outcomes.setdefault(name, {})
                o[j["reason"]] = o.get(j["reason"], 0) + 1
                o["exhaustive"] = o.get("exhaustive", 0) + int(j["exhaustive"])
            if rep == 0 and name == "subgraph":
                j = r.json()["limits"]
                o = outcomes.setdefault(name, {})
                o["truncated_nodes"] = o.get("truncated_nodes", 0) + int(j["truncated_nodes"])
                o["capped_any"] = o.get("capped_any", 0) + int(bool(j["capped"]))

    stats = c.get("/api/v1/graph/stats").json()
    result = {
        "meta": {
            "date": datetime.now(UTC).isoformat(timespec="seconds"),
            "machine": platform.machine(),
            "platform": platform.platform(),
            "n": args.n,
            "repeats": args.repeats,
            "seed": args.seed,
            "graph": stats,
            "errors": errors,
            "concurrency": 1,
        },
        "endpoints": {
            name: {
                "cold": summarize(v["cold"]),
                "warm": summarize(v["warm"]),
                "warm_server": summarize(server.get(name, [])),
                "outcomes": outcomes.get(name, {}),
            }
            for name, v in timings.items()
        },
    }
    out = json.dumps(result, indent=2)
    print(out)
    if args.out:
        Path(args.out).write_text(out + "\n")


if __name__ == "__main__":
    main()
