import pytest

from app.evaluation.judgments import JudgeDoc, judge
from app.evaluation.metrics import ndcg_at_k, precision_at_k, recall_at_k, reciprocal_rank

QRELS = {"a": 2, "b": 1, "c": 0, "d": 2}


def test_precision_and_recall() -> None:
    ranked = ["a", "c", "b", "x", "y"]
    assert precision_at_k(ranked, QRELS, 5) == pytest.approx(2 / 5)
    assert recall_at_k(ranked, QRELS, 5) == pytest.approx(2 / 3)
    assert recall_at_k(ranked, {}, 5) is None


def test_mrr() -> None:
    assert reciprocal_rank(["c", "x", "b"], QRELS) == pytest.approx(1 / 3)
    assert reciprocal_rank(["x"], QRELS) == 0.0


def test_ndcg_perfect_and_worse() -> None:
    assert ndcg_at_k(["a", "d", "b"], QRELS, 3) == pytest.approx(1.0)
    worse = ndcg_at_k(["b", "a", "d"], QRELS, 3)
    assert 0 < worse < 1
    assert ndcg_at_k(["x"], {}, 10) is None


def test_rule_judgments_grade_two_and_one() -> None:
    docs = [
        JudgeDoc("t1", {"conditions": ["Pancreatic Cancer"], "interventions": ["Sotorasib"]}),
        JudgeDoc("t2", {"conditions": ["Pancreatic Cancer"], "interventions": ["Gemcitabine"]}),
        JudgeDoc("t3", {"conditions": ["Asthma"], "interventions": ["Sotorasib"]}),
    ]
    q = {
        "grade2": [
            {"field": "conditions", "any": ["pancrea"]},
            {"field": "interventions", "any": ["sotorasib"]},
        ],
        "grade1": [{"field": "conditions", "any": ["pancrea"]}],
    }
    assert judge(docs, q) == {"t1": 2, "t2": 1}


def test_uninvert_mesh_headings() -> None:
    from app.evaluation.judgments import uninvert

    assert uninvert("Arthritis, Rheumatoid | Asthma") == "Rheumatoid Arthritis"


def test_capped_recall() -> None:
    from app.evaluation.metrics import capped_recall_at_k

    many = {f"d{i}": 1 for i in range(100)}
    assert capped_recall_at_k([f"d{i}" for i in range(10)], many, 10) == 1.0
    assert capped_recall_at_k(["a", "x"], {"a": 2}, 10) == 1.0
