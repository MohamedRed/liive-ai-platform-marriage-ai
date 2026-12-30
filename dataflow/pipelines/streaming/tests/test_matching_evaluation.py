import unittest

from dataflow.pipelines.streaming.utils.matching_evaluation import evaluate_case, evaluate_dataset


class MatchingEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.case = {"grades": {"a": 2, "b": 1, "c": 0}, "blocked": ["c"],
                     "retrieved": ["a", "b"], "ranked": ["a", "b"]}

    def test_perfect_ranking(self):
        result = evaluate_case(self.case, 2)
        for key in ("retrieval_recall", "recall_at_k", "precision_at_k", "ndcg_at_k"):
            self.assertEqual(result[key], 1.0)

    def test_reversed_ranking_is_worse(self):
        result = evaluate_case({**self.case, "ranked": ["b", "a"]}, 2)
        self.assertLess(result["ndcg_at_k"], 1)

    def test_retrieval_miss_is_visible(self):
        result = evaluate_case({**self.case, "retrieved": ["b"], "ranked": ["b"]}, 2)
        self.assertEqual(result["retrieval_recall"], 0.5)
        self.assertEqual(result["recall_at_k"], 0.5)

    def test_hard_exclusion_counted_even_below_k(self):
        result = evaluate_case({**self.case, "retrieved": ["a", "c"], "ranked": ["a", "c"]}, 1)
        self.assertEqual(result["ranking_hard_violations"], 1)

    def test_no_positive_cases_not_counted_as_perfect(self):
        empty = {"grades": {"x": 0}, "blocked": [], "retrieved": [], "ranked": []}
        result = evaluate_dataset([self.case, empty], 2)
        self.assertEqual(result["metrics"]["ndcg_at_k_case_count"], 1)
        self.assertEqual(result["metrics"]["no_relevant_candidates"], 1)

    def test_rejects_unjudged_or_duplicate_or_unretrieved_candidates(self):
        for bad in (
            {**self.case, "retrieved": ["a", "unknown"]},
            {**self.case, "ranked": ["a", "a"]},
            {**self.case, "retrieved": ["a"], "ranked": ["b"]},
        ):
            with self.assertRaises(ValueError):
                evaluate_case(bad)
