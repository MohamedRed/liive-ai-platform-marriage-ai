import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from dataflow.pipelines.streaming.scripts.compare_matching_configurations import FIXTURE, HOLDOUT
from dataflow.pipelines.streaming.utils.compatibility_benchmark import smoke_models
from dataflow.pipelines.streaming.utils.matching_experiments import (
    BASELINE, CONFIGURATIONS, ModelCallBudget, memoized_models, nonregressing,
    meaningful_gain, select_candidate, validate_splits, run_experiments,
)


class MatchingExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.development = json.loads(FIXTURE.read_text(encoding="utf-8"))
        cls.holdout = json.loads(HOLDOUT.read_text(encoding="utf-8"))

    def reference(self):
        return {"configuration": dict(BASELINE), "ndcg": 0.8, "recall": 0.9,
                "retrieval_recall": 1.0, "precision": 0.5, "conflicts_at_1": 1,
                "hard_violations": 0, "reranked_pairs": 10, "vector_queries": 10}

    def test_cost_saving_requires_no_quality_loss(self):
        baseline = self.reference()
        cheaper = {**baseline, "configuration": {"name": "cheaper"}, "reranked_pairs": 7}
        self.assertTrue(nonregressing(cheaper, baseline))
        self.assertTrue(meaningful_gain(cheaper, baseline))
        self.assertEqual(select_candidate([baseline, cheaper]), cheaper)
        regressed = {**cheaper, "recall": 0.8}
        self.assertEqual(select_candidate([baseline, regressed]), baseline)

    def test_hard_violation_blocks_selection_even_in_losing_arm(self):
        baseline = self.reference()
        good = {**baseline, "configuration": {"name": "good"}, "conflicts_at_1": 0}
        unsafe = {**good, "configuration": {"name": "unsafe"}, "hard_violations": 1}
        self.assertEqual(select_candidate([baseline, good, unsafe]), baseline)

    def test_splits_must_not_share_profiles(self):
        validate_splits(self.development, self.holdout)
        duplicate = copy.deepcopy(self.development)
        duplicate["cases"][0]["id"] = "renamed-case"
        with self.assertRaisesRegex(ValueError, "profiles overlap"):
            validate_splits(self.development, duplicate)

    def test_model_cache_budget_and_no_mutation_leak(self):
        models = smoke_models()
        budget = ModelCallBudget(2)
        wrapped = memoized_models(models, budget)
        result = wrapped.parser._get_statements_from_llm("question", "answer")
        result[0]["statement_text"] = "tampered"
        self.assertEqual(wrapped.parser._get_statements_from_llm("question", "answer")[0]["statement_text"],
                         "answer")
        wrapped.embedder._get_embedding("one")
        with self.assertRaisesRegex(RuntimeError, "budget exhausted"):
            wrapped.embedder._get_embedding("two")
        self.assertEqual(budget.calls["parser"], 1)
        self.assertEqual(budget.cache_hits["parser"], 1)

    def test_provider_mode_requires_budget_before_calls(self):
        model = SimpleNamespace(model_info={"mode": "provider_models"})
        with self.assertRaisesRegex(ValueError, "explicit model-call budget"):
            run_experiments(self.development, self.holdout, model)

    def test_full_experiment_isolation_and_holdout_limit(self):
        with patch("google.cloud.firestore.Client", side_effect=AssertionError("Unexpected cloud access")):
            report = run_experiments(self.development, self.holdout, smoke_models())
        self.assertFalse(report["hard_failure"])
        self.assertFalse(report["live_policy_changed"])
        self.assertEqual(len(report["development_results"]), len(CONFIGURATIONS))
        self.assertIn(report["holdout_configuration_count"], (1, 2))
        self.assertEqual(report["holdout_baseline"]["case_count"], len(self.holdout["cases"]))
        self.assertGreater(report["cache_hits"]["parser"], 0)
        self.assertGreater(report["cache_hits"]["embedding"], 0)


if __name__ == "__main__":
    unittest.main()
