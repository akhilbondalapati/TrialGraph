"""Latency benchmark against a running TrialGraph API.

    uv run --project backend python benchmarks/run_latency.py --base-url http://localhost:8000 \
        --modes lexical,semantic,hybrid --repeats 5 --concurrency 1

Cold vs. warm: the first pass over the query set is reported separately ("cold": first time
each query is seen by the process, so caches such as the query-embedding cache are empty);
later passes are "warm". PostgreSQL's buffer cache is warm in both unless the server was just
restarted; the restart state is recorded in the output metadata via --db-restarted.
"""

import argparse
import json
import platform
import statistics
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import httpx

HERE = Path(__file__).parent


def pct(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    k = (len(s) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summarize(samples: list[float]) -> dict[str, float]:
    return {
        "n": len(samples),
        "p50_ms": round(pct(samples, 0.50), 1),
        "p95_ms": round(pct(samples, 0.95), 1),
        "p99_ms": round(pct(samples, 0.99), 1),
        "mean_ms": round(statistics.fmean(samples), 1) if samples else float("nan"),
        "max_ms": round(max(samples), 1) if samples else float("nan"),
    }


def run(
    base: str,
    mode: str,
    queries: list[str],
    repeats: int,
    concurrency: int,
    page_size: int,
    entities: bool,
) -> dict:
    client = httpx.Client(base_url=base, timeout=30)
    cold: list[float] = []
    warm: list[float] = []
    server: list[float] = []
    errors = 0

    def one(q: str) -> tuple[float, float | None, bool]:
        t0 = time.perf_counter()
        params = {"q": q, "mode": mode, "page_size": page_size, "entities": entities}
        r = client.get("/api/v1/search", params=params)
        dt = (time.perf_counter() - t0) * 1000
        ok = r.status_code == 200
        return dt, (r.json()["timing_ms"]["total"] if ok else None), ok

    for rep in range(repeats):
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            for dt, srv, ok in pool.map(one, queries):
                if not ok:
                    errors += 1
                    continue
                (cold if rep == 0 else warm).append(dt)
                if srv is not None and rep > 0:
                    server.append(srv)
    return {
        "mode": mode,
        "entities": entities,
        "cold": summarize(cold),
        "warm": summarize(warm),
        "warm_server_side": summarize(server),
        "errors": errors,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--modes", default="lexical")
    ap.add_argument("--queries", default=str(HERE / "queries" / "latency.txt"))
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--page-size", type=int, default=20)
    ap.add_argument(
        "--entities", default="off", choices=["off", "on", "both"], help="entity ranking signal"
    )
    ap.add_argument("--db-restarted", action="store_true", help="record that PG was just restarted")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    queries = [
        line.strip()
        for line in Path(args.queries).read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    stats = httpx.get(f"{args.base_url}/api/v1/statistics", timeout=30)
    meta = {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "machine": platform.machine(),
        "platform": platform.platform(),
        "cpu": subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True
        ).stdout.strip()
        or platform.processor(),
        "queries": len(queries),
        "repeats": args.repeats,
        "concurrency": args.concurrency,
        "page_size": args.page_size,
        "db_restarted_before_run": args.db_restarted,
        "corpus": stats.json() if stats.status_code == 200 else None,
    }
    flags = {"off": [False], "on": [True], "both": [False, True]}[args.entities]
    results = [
        run(args.base_url, m, queries, args.repeats, args.concurrency, args.page_size, e)
        for m in args.modes.split(",")
        for e in flags
    ]
    out = {"meta": meta, "results": results}
    text = json.dumps(out, indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n")


if __name__ == "__main__":
    main()
