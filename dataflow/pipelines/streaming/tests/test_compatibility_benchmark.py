import copy
import json
import unittest
from unittest.mock import patch

from dataflow.pipelines.streaming.scripts.run_compatibility_benchmark import FIXTURE
from dataflow.pipelines.streaming.utils.compatibility_benchmark import (
    ExactCosineIndex, matches_filter, run_benchmark, smoke_models, validate_fixture,
)
from dataflow.pipelines.streaming.transforms.live_refresh_worker import NAMESPACE


class CompatibilityBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_complete_pool_labels_and_no_self_candidates(self):
        validate_fixture(self.fixture)
        for case in self.fixture["cases"]:
            self.assertEqual(set(case["grades"]), {r["id"] for r in case["candidates"]})

    def test_invalid_fixture_rejected(self):
        fixture = copy.deepcopy(self.fixture)
        del fixture["cases"][0]["grades"][fixture["cases"][0]["candidates"][0]["id"]]
        with self.assertRaises(ValueError):
            validate_fixture(fixture)

    def test_exact_index_metadata_filter_and_order(self):
        index = ExactCosineIndex()
        index.upsert(namespace=NAMESPACE, vectors=[
            ("best", [1, 0], {"user_id": "a", "facet": "attribute", "genders": ["male"]}),
            ("worse", [0, 1], {"user_id": "b", "facet": "attribute", "genders": ["male"]}),
            ("excluded", [1, 0], {"user_id": "c", "facet": "preference", "genders": ["male"]}),
        ])
        response = index.query(namespace=NAMESPACE, vector=[1, 0], top_k=2,
            filter={"user_id": {"$ne": "s"}, "facet": "attribute", "genders": {"$in": ["male"]}},
            include_metadata=True)
        self.assertEqual([hit.id for hit in response.matches], ["best", "worse"])
        with self.assertRaises(ValueError):
            matches_filter({"age": 30}, {"age": {"$unsupported": 31}})

    def test_production_methods_run_without_cloud_clients(self):
        with patch("google.cloud.firestore.Client", side_effect=AssertionError("Unexpected cloud access")), \
             patch("dataflow.pipelines.streaming.transforms.live_refresh_worker.access_secret",
                   side_effect=AssertionError("Unexpected secret access")):
            report = run_benchmark(self.fixture, smoke_models())
        self.assertEqual(report["models"]["mode"], "lexical_smoke_doubles")
        self.assertEqual(report["final"]["case_count"], 5)
        self.assertEqual(report["final"]["metrics"]["retrieval_hard_violations"], 0)
        self.assertEqual(report["final"]["metrics"]["ranking_hard_violations"], 0)
        empty = next(case for case in report["cases"] if case["id"] == "empty-eligible-pool")
        self.assertEqual(empty["ranked"], [])
        self.assertGreater(sum(case["reranked_pairs"] for case in report["cases"]), 0)
        self.assertGreater(sum(case["vector_queries"] for case in report["cases"]), 0)

    def test_ranking_outputs_do_not_depend_on_labels(self):
        first = run_benchmark(self.fixture, smoke_models())
        relabeled = copy.deepcopy(self.fixture)
        case = relabeled["cases"][0]
        case["grades"]["family-aligned"], case["grades"]["family-flexible"] = 1, 2
        second = run_benchmark(relabeled, smoke_models())
        self.assertEqual([row["ranked"] for row in first["cases"]],
                         [row["ranked"] for row in second["cases"]])


if __name__ == "__main__":
    unittest.main()
