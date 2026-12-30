"""Reproducible, credential-free stress tests of fictional interview rankings."""
import json
from statistics import mean, median
from time import perf_counter_ns

from ..utils.matching_evaluation import evaluate_dataset
from .cases import build_cases
from .topics import LANGUAGES
from .evidence import Reader, allowed, followups, score

ARMS = {
    "word": ("word", 0),
    "trigram": ("trigram", 0),
    "one_way": ("one_way", 0),
    "equal_weight": ("equal_weight", 0),
    "structured": ("reciprocal", 0),
    "context_4": ("reciprocal", 4),
    "context_8": ("reciprocal", 8),
    "context_16": ("reciprocal", 16),
    "context_32": ("reciprocal", 32),
    "rerank_word_top_3": ("reciprocal", 0),
    "uncached": ("reciprocal", 0),
}


def rank(source, pool, arm, reader):
    method, limit = ARMS[arm]
    peers = [target for target in pool if allowed(source, target)]
    if arm == "rerank_word_top_3":
        peers.sort(key=lambda target: (-score(reader, source, target, "word")[0], target.uid))
        peers = peers[:3]
    pairs = {target.uid: score(reader, source, target, method, limit) for target in peers}
    return list(pairs), sorted(pairs, key=lambda uid: (-pairs[uid][0], uid)), [size for _, size in pairs.values()]


def measure(cases, arm, k=2):
    reader = Reader(cache=arm != "uncached")
    rows = {"forward": [], "reverse": [], "mutual": []}
    elapsed, lengths, rankings = [], [], []
    for case in cases:
        started = perf_counter_ns()
        retrieved, ranked, sizes = rank(case.source, case.pool, arm, reader)
        elapsed.append((perf_counter_ns() - started) / 1_000_000)
        lengths.extend(sizes)
        rankings.append(ranked)
        for index, direction in enumerate(rows):
            rows[direction].append({
                "grades": {uid: grades[index] for uid, grades in case.grades.items()},
                "blocked": list(case.blocked), "retrieved": retrieved, "ranked": ranked,
            })
    metrics = {direction: evaluate_dataset(data, k)["metrics"] for direction, data in rows.items()}
    if any(metrics["mutual"][stage + "_hard_violations"] for stage in ("retrieval", "ranking")):
        raise ValueError("Hard eligibility regression")
    memo = [reader.decode.cache_info(), reader.vector.cache_info()]
    def group(indices):
        return evaluate_dataset([rows["mutual"][i] for i in indices], k)["metrics"]["ndcg_at_k"]

    return {
        "metrics": metrics,
        "ndcg_by_source_language": {
            language: group([i for i, case in enumerate(cases)
                             if next(iter(case.source.answers.values())).language == language])
            for language in LANGUAGES
            if any(next(iter(case.source.answers.values())).language == language for case in cases)
        },
        "ndcg_by_language_pair": {
            category: group(indices) for category in ("same", "mixed")
            if (indices := [i for i, case in enumerate(cases) if case.language_pair == category])
        },
        "median_ms_per_pool": round(median(elapsed), 3),
        "mean_structured_answers_per_pair": round(mean(lengths), 2),
        "cache_hits": sum(record.hits for record in memo),
        "cache_misses": sum(record.misses for record in memo),
    }, rankings


def question_metrics(cases):
    reader = Reader()
    selected = misses = duplicates = hits = possible = 0
    for case in cases:
        for target in case.pool:
            if not allowed(case.source, target):
                continue
            # Independent fixture labels use the structured draft and the recorded
            # second response, without looking at the decoder's classification.
            unresolved = {i for i, v in enumerate(target.attributes) if v == "?"}
            topics = [row.topic for row in target.answers.values() if row.role == "self"]
            unresolved.update(topic for topic in set(topics) if topics.count(topic) > 1)
            actual = followups(reader, case.source, target)
            possible += len(unresolved)
            selected += len(actual)
            hits += len(set(actual) & unresolved)
            duplicates += len(actual) - len(set(actual))
            misses += len(unresolved - set(actual))
    return {"clarifications": selected, "needed": possible, "missed": misses, "repeated": duplicates,
            "target_precision": hits / selected if selected else None,
            "target_recall": hits / possible if possible else None}


def run():
    report = {"version": 1, "label_kind": "synthetic", "reviewed": False, "promotion_allowed": False,
              "provider_requests": 0, "provider_cost_eur": 0, "k": 2}
    for split in ("development", "holdout"):
        cases = build_cases(split)
        arms, rankings = {}, {}
        for name in ARMS:
            arms[name], rankings[name] = measure(cases, name)
        if rankings["uncached"] != rankings["structured"]:
            raise ValueError("Caching changed rankings")
        report[split] = {"case_count": len(cases), "judgments": sum(len(case.grades) for case in cases),
                         "arms": arms, "questions": question_metrics(cases)}
    return report


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, allow_nan=False))
