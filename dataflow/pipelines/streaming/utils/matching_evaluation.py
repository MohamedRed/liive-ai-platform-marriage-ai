"""Offline matching metrics. Labels must be independently reviewed for real evaluation."""

from __future__ import annotations

import math


def _ids(values):
    if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values):
        raise ValueError("Expected a list of nonempty candidate IDs")
    if len(set(values)) != len(values):
        raise ValueError("Duplicate candidate IDs")
    return values


def evaluate_case(case, k=5):
    """Evaluate a single source profile with a fully labeled candidate pool.

    Grades: 0 unsuitable, 1 plausible, 2 strong. Blocked candidates are
    independently labeled hard exclusions; their grade must be zero.
    Unjudged candidates fail validation rather than becoming negative labels.
    """
    if type(k) is not int or k < 1:
        raise ValueError("k must be positive")
    grades = case["grades"]
    if not isinstance(grades, dict) or any(
        not isinstance(uid, str) or not uid or type(g) is not int or g not in (0, 1, 2)
        for uid, g in grades.items()
    ):
        raise ValueError("Invalid relevance grades")
    blocked = set(_ids(case["blocked"]))
    retrieved = _ids(case["retrieved"])
    ranked = _ids(case["ranked"])
    if not blocked <= grades.keys() or any(grades[uid] != 0 for uid in blocked):
        raise ValueError("Hard exclusions must have zero relevance")
    if not set(retrieved + ranked) <= grades.keys():
        raise ValueError("Unjudged candidate")
    if not set(ranked) <= set(retrieved):
        raise ValueError("Ranking includes an unretrieved candidate")
    relevant = {uid for uid, grade in grades.items() if grade > 0}
    top = ranked[:k]
    hits = len(relevant.intersection(top))
    dcg = sum((2 ** grades[uid] - 1) / math.log2(i + 2) for i, uid in enumerate(top))
    ideal = sorted(grades.values(), reverse=True)[:k]
    idcg = sum((2 ** grade - 1) / math.log2(i + 2) for i, grade in enumerate(ideal))
    return {
        "retrieval_recall": len(relevant.intersection(retrieved)) / len(relevant) if relevant else None,
        "recall_at_k": hits / len(relevant) if relevant else None,
        "precision_at_k": hits / k,
        "ndcg_at_k": dcg / idcg if idcg else None,
        "retrieval_hard_violations": len(blocked.intersection(retrieved)),
        "ranking_hard_violations": len(blocked.intersection(ranked)),
        "no_relevant_candidates": not relevant,
        "returned_candidates": len(ranked),
    }


def evaluate_dataset(cases, k=5):
    if not isinstance(cases, list) or not cases:
        raise ValueError("Expected at least one labeled case")
    results = [evaluate_case(case, k) for case in cases]
    metrics = {}
    for name in ("retrieval_recall", "recall_at_k", "precision_at_k", "ndcg_at_k"):
        values = [row[name] for row in results if row[name] is not None]
        metrics[name] = sum(values) / len(values) if values else None
        metrics[name + "_case_count"] = len(values)
    for name in ("retrieval_hard_violations", "ranking_hard_violations", "no_relevant_candidates"):
        metrics[name] = sum(row[name] for row in results)
    return {"k": k, "case_count": len(results), "metrics": metrics}
