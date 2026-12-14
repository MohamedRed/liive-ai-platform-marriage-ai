"""Bounded, progressive tuning on fresh, independently reviewed fictional data.

The producer is trusted infrastructure. A provenance flag is not proof of
review or permission to export private data. Only a restricted, approved
fictional benchmark feed should be readable by the scheduled job.
"""

from __future__ import annotations

from .incremental_refresh import digest
from .matching_experiments import (
    ModelCallBudget, memoized_models, summarize, nonregressing, meaningful_gain,
    validate_splits,
)
from .compatibility_benchmark import run_benchmark
from .matching_policy import neighbouring_configurations, validated_parameters

MIN_POSITIVE_CASES = 30
MAX_CASES_PER_SPLIT = 100
MAX_CANDIDATES_PER_CASE = 30
MAX_REVIEW_AGE_SECONDS = 30 * 24 * 3600
RANKING_K = 3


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


def choose(results):
    reference = results[0]
    if any(row["hard_violations"] for row in results):
        return reference
    feasible = [row for row in results[1:] if per_case_nonregressing(row, reference)
                and meaningful_gain(row, reference)]
    return min(feasible, key=lambda row: (row["conflicts_at_1"], -row["ndcg"],
               -row["recall"], -row["retrieval_recall"], row["reranked_pairs"],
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
    development_results = [run(development, cfg, dev_models) for cfg in configurations]
    chosen = choose(development_results)
    del dev_models
    holdout_models = memoized_models(models, budget)
    reference = run(holdout, configurations[0], holdout_models)
    comparison = (reference if chosen is development_results[0]
                  else run(holdout, chosen["configuration"], holdout_models))
    hard_failure = any(row["hard_violations"] for row in
                       [*development_results, reference, comparison])
    safe = not hard_failure and per_case_nonregressing(comparison, reference)
    changed = (chosen is not development_results[0] and safe
               and meaningful_gain(comparison, reference))
    # Fresh evaluation of the incumbent can extend its lifetime even when no
    # candidate wins. Never promote when a hard exclusion test fails.
    selected = chosen if changed else development_results[0]
    params = validated_parameters({k: v for k, v in selected["configuration"].items() if k != "name"})
    return {
        "parameters": params, "promote": changed, "hard_failure": hard_failure,
        "incumbent_validated": not hard_failure,
        "decision": ("blocked_hard_violations" if hard_failure else
                     "promote_validated_neighbour" if changed else "retain_incumbent"),
        "development_cases": development_results[0]["case_count"],
        "holdout_cases": reference["case_count"],
        "holdout_baseline_ndcg": reference["ndcg"],
        "holdout_candidate_ndcg": comparison["ndcg"],
        "holdout_baseline_pairs": reference["reranked_pairs"],
        "holdout_candidate_pairs": comparison["reranked_pairs"],
        "configurations_tested": len(configurations),
        **budget.report(),
    }
