"""Paired randomization (sign-flip) test between two systems in a run_eval results file.

    python benchmarks/significance.py --split test --a lexical --b hybrid_minilm --metric ndcg10

Two-sided p-value for the mean per-query difference (b - a). With ~21 queries per split,
differences of a few nDCG points are usually not distinguishable from noise; report p with
every comparison instead of declaring a winner from the means alone.
"""

import argparse
import json
import random
from pathlib import Path

HERE = Path(__file__).parent


def paired_randomization(diffs: list[float], rounds: int, seed: int) -> float:
    rng = random.Random(seed)  # noqa: S311 - statistical resampling, not cryptography
    observed = abs(sum(diffs) / len(diffs))
    hits = 0
    for _ in range(rounds):
        s = sum(d if rng.random() < 0.5 else -d for d in diffs) / len(diffs)
        if abs(s) >= observed - 1e-12:
            hits += 1
    return hits / rounds


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test")
    ap.add_argument("--a", default="lexical")
    ap.add_argument("--b", default="hybrid_minilm")
    ap.add_argument("--metric", default="ndcg10")
    ap.add_argument("--rounds", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--results", default=None, help="results file (default: eval-<split>.json)")
    args = ap.parse_args()

    path = Path(args.results) if args.results else HERE / "results" / f"eval-{args.split}.json"
    res = json.loads(path.read_text())["results"]
    pa, pb = res[args.a]["per_query"], res[args.b]["per_query"]
    diffs = [pb[q][args.metric] - pa[q][args.metric] for q in pa]
    p = paired_randomization(diffs, args.rounds, args.seed)
    wins = sum(d > 1e-9 for d in diffs)
    losses = sum(d < -1e-9 for d in diffs)
    mean = sum(diffs) / len(diffs)
    ties = len(diffs) - wins - losses
    print(
        f"{args.split}: {args.b} - {args.a} on {args.metric}: mean {mean:+.4f}, p={p:.3f}, "
        f"n={len(diffs)}, wins={wins}, losses={losses}, ties={ties}"
    )


if __name__ == "__main__":
    main()
