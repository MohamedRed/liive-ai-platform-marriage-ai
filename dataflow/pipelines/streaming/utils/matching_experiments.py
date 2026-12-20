"""Offline configuration selection. Never publishes a live matching policy.

Development experiments use one shared model sample per identical request.
Only the baseline and one shortlisted configuration see holdout results.
The bundled labels are authored synthetic diagnostics, not outcome data.
"""

from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace

from .compatibility_benchmark import run_benchmark, validate_fixture

BASELINE = {"name": "baseline", "top_k": 20, "rerank_top_n": 10,
            "preference_weight": 1.0, "attribute_weight": 0.4}
CONFIGURATIONS = (
    BASELINE,
    {**BASELINE, "name": "attribute_0", "attribute_weight": 0.0},
    {**BASELINE, "name": "attribute_02", "attribute_weight": 0.2},
    {**BASELINE, "name": "attribute_08", "attribute_weight": 0.8},
    {**BASELINE, "name": "attribute_1", "attribute_weight": 1.0},
    {**BASELINE, "name": "preference_06", "preference_weight": 0.6},
    {**BASELINE, "name": "retrieval_1", "top_k": 1},
    {**BASELINE, "name": "retrieval_2", "top_k": 2},
    {**BASELINE, "name": "retrieval_5", "top_k": 5},
    {**BASELINE, "name": "shortlist_2", "rerank_top_n": 2},
    {**BASELINE, "name": "shortlist_3", "rerank_top_n": 3},
)
MIN_QUALITY_GAIN = 0.02
MIN_PAIR_SAVING = 0.20
EPSILON = 1e-12


class RerankingExperimentError(RuntimeError):
    """An individual experimental arm failed the inference contract."""


class ModelCallBudget:
    """Count logical parsing/embedding/reranking calls, not dollars or tokens.

    Provider retries may generate additional network requests. A failure
    aborts the experiment; it is not interpreted as a bad relevance score.
    """

    def __init__(self, limit=None):
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError("Model call limit must be a positive integer")
        self.limit = limit
        self.calls = {"parser": 0, "embedding": 0, "reranker": 0}
        self.cache_hits = {key: 0 for key in self.calls}

    def consume(self, stage):
        if self.limit is not None and sum(self.calls.values()) >= self.limit:
            raise RuntimeError("Experiment model-call budget exhausted")
        self.calls[stage] += 1

    def report(self):
        return {"logical_model_calls": dict(self.calls), "cache_hits": dict(self.cache_hits),
                "call_limit": self.limit}


def memoized_models(models, budget):
    """Share exact input results within a split, never across model versions.

    The cache is in memory for this experiment only. Reusing stochastic model
    responses reduces confounding and cost, but does not measure run-to-run
    variance. Exceptions and unsuccessful reranker responses are not cached.
    """
    reranker_proxy = SimpleNamespace(last_request_metrics=None)
    embedder_proxy = SimpleNamespace(last_request_metrics=None)

    def wrap(stage, fn, validate=None, *, meter=None, proxy=None):
        cache = {}

        def call(*args, **kwargs):
            key = (args, tuple(sorted(kwargs.items())))
            if key in cache:
                budget.cache_hits[stage] += 1
                value, measured = deepcopy(cache[key])
                if proxy is not None:
                    proxy.last_request_metrics = measured
                return value
            budget.consume(stage)
            value = fn(*args, **kwargs)
            if validate is not None:
                validate(value)
            measured = getattr(meter, "last_request_metrics", None)
            cache[key] = deepcopy((value, measured))
            if proxy is not None:
                proxy.last_request_metrics = deepcopy(measured)
            return value
        return call

    def validate_rank(value):
        if not isinstance(value, tuple) or len(value) != 3 or value[2] is not None:
            raise RerankingExperimentError("Reranking failed during experiment")

    reranker_proxy._get_compatibility_score_and_questions = wrap(
        "reranker", models.reranker._get_compatibility_score_and_questions, validate_rank,
        meter=models.reranker, proxy=reranker_proxy)
    embedder_proxy._get_embedding = wrap("embedding", models.embedder._get_embedding,
                                         meter=models.embedder, proxy=embedder_proxy)
    return SimpleNamespace(
        parser=SimpleNamespace(_get_statements_from_llm=wrap(
            "parser", models.parser._get_statements_from_llm)),
        embedder=embedder_proxy,
        cross=models.cross,
        reranker=reranker_proxy,
        model_info=models.model_info,
    )


def validate_splits(development, holdout):
    validate_fixture(development)
    validate_fixture(holdout)
    def ids(fixture):
        return {row["id"] for case in fixture["cases"]
                for row in [case["source"], *case["candidates"]]}
    if ids(development) & ids(holdout):
        raise ValueError("Development and holdout profiles overlap")
    if {c["id"] for c in development["cases"]} & {c["id"] for c in holdout["cases"]}:
        raise ValueError("Development and holdout cases overlap")
    for fixture in (development, holdout):
        if not any(g > 0 for case in fixture["cases"] for g in case["grades"].values()):
            raise ValueError("Both splits require positive labels for ranking evaluation")


def summarize(report, configuration):
    metrics = report["final"]["metrics"]
    measured = [item for case in report["cases"] for item in case.get("rerank_measurements", [])]
    embedding_rows = [row for case in report["cases"] for row in case.get("embedding_measurements", [])]
    vectors = sum(case["statement_vectors"] for case in report["cases"])
    embeddings_complete = vectors > 0 and len(embedding_rows) == vectors
    pairs = sum(row["reranked_pairs"] for row in report["cases"])
    complete = pairs > 0 and len(measured) == pairs
    return {
        "configuration": dict(configuration),
        "case_count": report["final"]["case_count"],
        "scoreboard_ndcg": report["scoreboard"]["metrics"]["ndcg_at_k"],
        "ndcg": metrics["ndcg_at_k"],
        "recall": metrics["recall_at_k"],
        "retrieval_recall": metrics["retrieval_recall"],
        "precision": metrics["precision_at_k"],
        "hard_violations": metrics["retrieval_hard_violations"] + metrics["ranking_hard_violations"],
        "conflicts_at_1": report["final_conflict_at_1_cases"],
        "reranked_pairs": pairs,
        "embedding_measurements_complete": embeddings_complete,
        "embedding_estimated_usd": sum(row["estimated_usd"] for row in embedding_rows) if embeddings_complete else None,
        "embedding_request_seconds": sum(row["elapsed_seconds"] for row in embedding_rows) if embeddings_complete else None,
        "embedding_input_tokens": sum(row["input_tokens"] for row in embedding_rows) if embeddings_complete else None,
        "rerank_measurements_complete": complete,
        "rerank_input_tokens": sum(row["input_tokens"] for row in measured) if complete else None,
        "rerank_output_tokens": sum(row["output_tokens"] for row in measured) if complete else None,
        "rerank_estimated_usd": sum(row["estimated_uncached_usd"] for row in measured) if complete else None,
        "rerank_request_seconds": sum(row["elapsed_seconds"] for row in measured) if complete else None,
        "served_models": sorted({row["served_model"] for row in measured}),
        "vector_queries": sum(row["vector_queries"] for row in report["cases"]),
        "ranked_by_case": {row["id"]: row["ranked"] for row in report["cases"]},
        "case_metrics": {row["id"]: {**row["final_metrics"], "conflict_at_1": row["final_conflict_at_1"]}
                         for row in report["cases"]},
    }


def nonregressing(candidate, baseline):
    """Do not trade hard exclusions, recall, rank quality or conflicts for cost."""
    return (
        candidate["hard_violations"] == baseline["hard_violations"] == 0
        and candidate["conflicts_at_1"] <= baseline["conflicts_at_1"]
        and all(candidate[key] is not None and baseline[key] is not None
                and candidate[key] + EPSILON >= baseline[key]
                for key in ("ndcg", "recall", "retrieval_recall", "precision"))
    )


def quality_gain(candidate, baseline):
    return (candidate["conflicts_at_1"] < baseline["conflicts_at_1"]
            or any(candidate[key] - baseline[key] >= MIN_QUALITY_GAIN - EPSILON
                   for key in ("ndcg", "recall", "retrieval_recall")))


def meaningful_gain(candidate, baseline):
    fewer_pairs = baseline["reranked_pairs"] - candidate["reranked_pairs"]
    return (quality_gain(candidate, baseline) or (baseline["reranked_pairs"] > 0
            and fewer_pairs / baseline["reranked_pairs"] >= MIN_PAIR_SAVING))


def select_candidate(results):
    baseline = results[0]
    if baseline["configuration"]["name"] != "baseline":
        raise ValueError("First configuration must be the reference baseline")
    # A violation in ANY tested arm is an engineering failure; do not
    # disguise it by recommending one of the other configurations.
    if any(row["hard_violations"] for row in results):
        return baseline
    eligible = [row for row in results[1:]
                if nonregressing(row, baseline) and meaningful_gain(row, baseline)]
    return min(eligible, key=lambda r: (
        r["conflicts_at_1"], -r["ndcg"], -r["recall"], -r["retrieval_recall"],
        -r["precision"], r["reranked_pairs"], r["vector_queries"],
        r["configuration"]["name"],
    )) if eligible else baseline


def run_experiments(development, holdout, models, *, k=3, max_model_calls=None):
    validate_splits(development, holdout)
    if models.model_info.get("mode") == "provider_models" and max_model_calls is None:
        raise ValueError("Paid experiments require an explicit model-call budget")
    budget = ModelCallBudget(max_model_calls)

    def run(fixture, configuration, wrapped):
        params = {key: value for key, value in configuration.items() if key != "name"}
        return summarize(run_benchmark(fixture, wrapped, k=k, **params), configuration)

    dev_models = memoized_models(models, budget)
    development_results = [run(development, cfg, dev_models) for cfg in CONFIGURATIONS]
    candidate = select_candidate(development_results)
    del dev_models

    # No configuration search on the holdout: evaluate only reference and
    # preselected candidate. If it fails, keep baseline, not runner-up.
    holdout_models = memoized_models(models, budget)
    reference = run(holdout, BASELINE, holdout_models)
    chosen_config = candidate["configuration"]
    comparison = (reference if chosen_config["name"] == "baseline"
                  else run(holdout, chosen_config, holdout_models))
    hard_failure = any(row["hard_violations"] for row in
                       [*development_results, reference, comparison])
    if hard_failure:
        decision = "blocked_hard_violations"
    elif chosen_config["name"] == "baseline":
        decision = "retain_baseline_no_development_gain"
    elif not nonregressing(comparison, reference) or not meaningful_gain(comparison, reference):
        decision = "retain_baseline_holdout_failed"
    else:
        decision = "candidate_for_independent_validation"

    return {
        "label_kind": "synthetic", "development_fixture": development["fixture_version"],
        "holdout_fixture": holdout["fixture_version"], "models": models.model_info,
        "k": k, "decision": decision, "hard_failure": hard_failure,
        "live_policy_changed": False,
        "selection_rule": {"min_quality_gain": MIN_QUALITY_GAIN,
                           "min_reranked_pair_saving": MIN_PAIR_SAVING,
                           "require_no_metric_regression": True},
        "development_results": development_results,
        "shortlisted_configuration": chosen_config,
        "holdout_baseline": reference,
        "holdout_comparison": comparison,
        "holdout_configuration_count": 1 if chosen_config["name"] == "baseline" else 2,
        **budget.report(),
    }
