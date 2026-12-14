# Matching evaluation fixture

This dataset is entirely fictional. Its ranked IDs are authored examples, not
outputs from the matching model. Passing CI verifies metric implementation only.

For actual evaluation, construct consented or fictional profile pairs reviewed
independently by qualified reviewers, with separate hard eligibility labels and
graded compatibility judgments. Use distinct training and holdout cohorts, and
keep unknown/unjudged candidates separate from negative judgments. Capture
retrieval and final ranking from the same evaluation snapshot. Do not commit
real interview text or identifying information to the repository.

Run from the repository root:

    python3 -m dataflow.pipelines.streaming.scripts.evaluate_matching dataflow/pipelines/streaming/tests/fixtures/matching_evaluation.json --k 5

The CLI fails on final hard-exclusion violations. Other metrics are descriptive
until meaningful baselines and release thresholds are established. Recall and
nDCG exclude cases with no positive labels and report their denominators.
Precision uses k as its denominator, penalizing short lists. These metrics
measure agreement with labels, not probability of marriage success.
