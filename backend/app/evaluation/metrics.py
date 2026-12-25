"""Ranking metrics. ``qrels`` maps doc id -> graded relevance (0, 1, 2); missing = 0.

- P@k: fraction of the top k with relevance >= 1 (binary).
- R@k: relevant docs in the top k / all relevant docs (exact here: judgments cover the corpus).
- capped R@k: relevant in top k / min(k, #relevant) (BEIR-style; comparable across queries).
- MRR: 1 / rank of the first relevant doc (0 if none in the ranking).
- nDCG@k: graded, gain = 2^rel - 1, log2 discount, normalized by the ideal ranking.
"""

import math


def precision_at_k(ranked: list[str], qrels: dict[str, int], k: int) -> float:
    return sum(1 for d in ranked[:k] if qrels.get(d, 0) >= 1) / k


def recall_at_k(ranked: list[str], qrels: dict[str, int], k: int) -> float | None:
    relevant = sum(1 for v in qrels.values() if v >= 1)
    if relevant == 0:
        return None
    return sum(1 for d in ranked[:k] if qrels.get(d, 0) >= 1) / relevant


def capped_recall_at_k(ranked: list[str], qrels: dict[str, int], k: int) -> float | None:
    """hits@k / min(k, #relevant): attainable maximum is 1 even with hundreds of relevant docs."""
    relevant = sum(1 for v in qrels.values() if v >= 1)
    if relevant == 0:
        return None
    return sum(1 for d in ranked[:k] if qrels.get(d, 0) >= 1) / min(k, relevant)


def reciprocal_rank(ranked: list[str], qrels: dict[str, int]) -> float:
    for i, d in enumerate(ranked, start=1):
        if qrels.get(d, 0) >= 1:
            return 1.0 / i
    return 0.0


def dcg(gains: list[int]) -> float:
    return sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(gains))


def ndcg_at_k(ranked: list[str], qrels: dict[str, int], k: int) -> float | None:
    ideal = sorted((v for v in qrels.values() if v > 0), reverse=True)[:k]
    if not ideal:
        return None
    return dcg([qrels.get(d, 0) for d in ranked[:k]]) / dcg(ideal)
