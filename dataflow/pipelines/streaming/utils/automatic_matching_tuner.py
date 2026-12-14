"""Bounded, progressive tuning on fresh, independently reviewed fictional data.

The producer is trusted infrastructure. A provenance flag is not proof of
review or permission to export private data. Only a restricted, approved
fictional benchmark feed should be readable by the scheduled job.
"""

from __future__ import annotations

from .incremental_refresh import digest
from .matching_experiments import (
    ModelCallBudget, memoized_models, summarize, nonregressing, meaningful_gain, quality_gain,
    validate_splits, RerankingExperimentError,
)
from .compatibility_benchmark import run_benchmark
from .matching_policy import neighbouring_configurations, validated_parameters

MIN_POSITIVE_CASES = 30
MAX_CASES_PER_SPLIT = 100
MAX_CANDIDATES_PER_CASE = 30
MAX_REVIEW_AGE_SECONDS = 30 * 24 * 3600
RANKING_K = 3
# Explicit engineering envelopes, not learned quality targets.
MAX_COST_RATIO = 2.0
MAX_LATENCY_RATIO = 1.5
MIN_RESOURCE_SAVING = 0.20


def validate_reviewed_bundle(bundle, now_us):
    """Require a new, human-reviewed, disjoint fictional evaluation bundle."""
    if not isinstance(bundle, dict) or bundle.get("schema") != 1:
        raise ValueError("Unrecognized reviewed bundle schema")
    if bundle.get("data_kind") != "reviewed_fictional" or bundle.get("approved") is not True:
        raise ValueError("Only explicitly approved reviewed fictional profiles may be used")
    reviewers = bundle.get("reviewer_ids")
    if (not isinstance(reviewers, list) or any(not isinstance(r, str) or not r for r in reviewers)
            or len(set(reviewers)) < 2):
        raise ValueError("Two independent reviewer identifiers required")
    reviewed_at = bundle.get("reviewed_at_us")
    if type(reviewed_at) is not int or not 0 <= now_us - reviewed_at <= MAX_REVIEW_AGE_SECONDS * 1_000_000:
        raise ValueError("Review is stale or invalid")
    development, holdout = bundle["development"], bundle["holdout"]
    for fixture in (development, holdout):
        if fixture.get("label_kind") != "reviewed_fictional":
            raise ValueError("Synthetic diagnostics cannot authorize promotion")
        cases = fixture["cases"]
        if not MIN_POSITIVE_CASES <= len(cases) <= MAX_CASES_PER_SPLIT:
            raise ValueError("Reviewed fixture case count outside bounds")
        if any(not 1 <= len(case["candidates"]) <= MAX_CANDIDATES_PER_CASE for case in cases):
            raise ValueError("Candidate pool outside experiment bounds")
        if sum(any(grade > 0 for grade in case["grades"].values()) for case in cases) < MIN_POSITIVE_CASES:
            raise ValueError("Insufficient positive-label cases")
        profile_ids = [row["id"] for case in cases for row in [case["source"], *case["candidates"]]]
        if len(profile_ids) != len(set(profile_ids)):
            raise ValueError("Profile repeated within reviewed split")
    validate_splits(development, holdout)
    # Reserve source IDs and normalized interview material individually.
    # Relabeling or adding a case cannot reuse most of an earlier holdout.
    def interview_key(record):
        pairs = [[qa.get("question", ""), qa.get("answer", "")]
                 for qa in record["questions"].values()]
        return digest(sorted(digest(pair) for pair in pairs))
    dev_records = [row for case in development["cases"] for row in [case["source"], *case["candidates"]]]
    holdout_sources = [case["source"] for case in holdout["cases"]]
    source_keys = [interview_key(row) for row in holdout_sources]
    if len(source_keys) != len(set(source_keys)) or set(source_keys) & {interview_key(row) for row in dev_records}:
        raise ValueError("Holdout source interview material overlaps")
    consumed_keys = sorted(
        [digest(["holdout_source_id", row["id"]]) for row in holdout_sources]
        + [digest(["holdout_interview", key]) for key in source_keys]
    )
    return development, holdout, digest(bundle), consumed_keys


def per_case_nonregressing(candidate, reference):
    """A mean improvement must not hide a failed individual diagnostic."""
    if not nonregressing(candidate, reference):
        return False
    current, previous = candidate["case_metrics"], reference["case_metrics"]
    if current.keys() != previous.keys():
        return False
    for case_id, old in previous.items():
        new = current[case_id]
        if new["conflict_at_1"] and not old["conflict_at_1"]:
            return False
        if new["retrieval_hard_violations"] or new["ranking_hard_violations"]:
            return False
        for metric in ("retrieval_recall", "recall_at_k", "ndcg_at_k"):
            if old[metric] is None:
                if new[metric] is not None:
                    return False
            elif new[metric] is None or new[metric] + 1e-12 < old[metric]:
                return False
    return True


def inference_resource_gate(candidate, reference):
    """Compare measured request usage, not total service cost or latency."""
    if not candidate.get("rerank_measurements_complete") or not reference.get("rerank_measurements_complete"):
        return False
    return (candidate["rerank_estimated_usd"] <= reference["rerank_estimated_usd"] * MAX_COST_RATIO
            and candidate["rerank_request_seconds"] <= reference["rerank_request_seconds"] * MAX_LATENCY_RATIO)


def measured_resources_ok(candidate, reference):
    if not inference_resource_gate(candidate, reference):
        return False
    if not all(row["embedding_measurements_complete"] for row in (candidate, reference)):
        return False
    return (total_estimated_cost(candidate) <= total_estimated_cost(reference) * MAX_COST_RATIO
            and candidate["embedding_request_seconds"]
            <= reference["embedding_request_seconds"] * MAX_LATENCY_RATIO)


def total_estimated_cost(row):
    return row["embedding_estimated_usd"] + row["rerank_estimated_usd"]


def measured_gain(candidate, reference):
    # Switching vector spaces requires rebuilding the active catalogue. A
    # resource-only win for that arm needs a meaningful embedding saving and
    # must also reduce the combined measured embedding and reranking cost.
    settings, baseline = candidate.get("configuration", {}), reference.get("configuration", {})
    if settings.get("embedding_model") != baseline.get("embedding_model"):
        if quality_gain(candidate, reference):
            return True
        return (total_estimated_cost(candidate) < total_estimated_cost(reference)
                and candidate["embedding_estimated_usd"]
                <= reference["embedding_estimated_usd"] * (1 - MIN_RESOURCE_SAVING))
    if meaningful_gain(candidate, reference):
        return True
    for key in ("rerank_estimated_usd", "rerank_request_seconds"):
        old, new = reference.get(key), candidate.get(key)
        if old is not None and new is not None and old > 0 and new <= old * (1 - MIN_RESOURCE_SAVING):
            return True
    return False


def choose(results, *, require_measurements=False):
    reference = results[0]
    if any(row["hard_violations"] for row in results):
        return reference
    feasible = [row for row in results[1:] if per_case_nonregressing(row, reference)
                and (measured_resources_ok(row, reference) if require_measurements else True)
                and (measured_gain(row, reference) if require_measurements else meaningful_gain(row, reference))]
    return min(feasible, key=lambda row: (row["conflicts_at_1"], -row["ndcg"],
               -row["recall"], -row["retrieval_recall"],
               total_estimated_cost(row) if require_measurements else 0,
               row.get("rerank_request_seconds") if row.get("rerank_request_seconds") is not None else float("inf"),
               row["reranked_pairs"],
               row["vector_queries"], row["configuration"]["name"])) if feasible else reference


def evaluate_neighbours(development, holdout, models, incumbent, max_model_calls):
    """Evaluate bounded neighbours around the CURRENT policy; no holdout search."""
    if models.model_info.get("mode") != "provider_models":
        raise ValueError("Automatic policy promotion requires actual model evaluation")
    if type(max_model_calls) is not int or max_model_calls < 1:
        raise ValueError("Positive logical call budget required")
    validate_splits(development, holdout)
    if any(f["label_kind"] != "reviewed_fictional" for f in (development, holdout)):
        raise ValueError("Automatic policy promotion requires reviewed labels")
    budget = ModelCallBudget(max_model_calls)
    configurations = list(neighbouring_configurations(incumbent))

    def run(fixture, configuration, wrapped):
        params = {key: value for key, value in configuration.items() if key != "name"}
        return summarize(run_benchmark(fixture, wrapped, k=RANKING_K, **params), configuration)

    dev_models = memoized_models(models, budget)
    development_results = [run(development, configurations[0], dev_models)]
    failed_arms = []
    for config in configurations[1:]:
        try:
            development_results.append(run(development, config, dev_models))
        except RerankingExperimentError:
            failed_arms.append(config["name"])
    chosen = choose(development_results, require_measurements=True)
    del dev_models
    holdout_models = memoized_models(models, budget)
    reference = run(holdout, configurations[0], holdout_models)
    holdout_failed = False
    comparison = reference
    if chosen is not development_results[0]:
        try:
            comparison = run(holdout, chosen["configuration"], holdout_models)
        except RerankingExperimentError:
            holdout_failed = True
            failed_arms.append("holdout:" + chosen["configuration"]["name"])
    hard_failure = any(row["hard_violations"] for row in
                       [*development_results, reference, comparison])
    measured_incumbent = all(row["rerank_measurements_complete"] and row["embedding_measurements_complete"]
                             for row in (development_results[0], reference))
    safe = (not hard_failure and not holdout_failed and measured_incumbent
            and per_case_nonregressing(comparison, reference)
            and measured_resources_ok(comparison, reference))
    changed = (chosen is not development_results[0] and safe
               and measured_gain(comparison, reference))
    # Fresh evaluation of the incumbent can extend its lifetime even when no
    # candidate wins. Never promote when a hard exclusion test fails.
    selected = chosen if changed else development_results[0]
    params = validated_parameters({k: v for k, v in selected["configuration"].items() if k != "name"})
    return {
        "parameters": params, "promote": changed, "hard_failure": hard_failure,
        "incumbent_validated": not hard_failure and measured_incumbent,
        "decision": ("blocked_hard_violations" if hard_failure else
                     "promote_validated_neighbour" if changed else "retain_incumbent"),
        "development_cases": development_results[0]["case_count"],
        "holdout_cases": reference["case_count"],
        "holdout_baseline_ndcg": reference["ndcg"],
        "holdout_candidate_ndcg": comparison["ndcg"],
        "holdout_baseline_pairs": reference["reranked_pairs"],
        "holdout_candidate_pairs": comparison["reranked_pairs"],
        "configurations_tested": len(configurations),
        "failed_arms": failed_arms,
        "holdout_baseline_estimated_usd": reference["rerank_estimated_usd"],
        "holdout_candidate_estimated_usd": comparison["rerank_estimated_usd"],
        "holdout_baseline_request_seconds": reference["rerank_request_seconds"],
        "holdout_candidate_request_seconds": comparison["rerank_request_seconds"],
        "holdout_baseline_embedding_usd": reference["embedding_estimated_usd"],
        "holdout_candidate_embedding_usd": comparison["embedding_estimated_usd"],
        "holdout_baseline_embedding_model": reference["configuration"]["embedding_model"],
        "holdout_candidate_embedding_model": comparison["configuration"]["embedding_model"],
        "holdout_baseline_models": reference["served_models"],
        "holdout_candidate_models": comparison["served_models"],
        **budget.report(),
    }
