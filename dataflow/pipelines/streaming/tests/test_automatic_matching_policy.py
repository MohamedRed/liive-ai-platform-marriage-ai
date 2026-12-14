import copy
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from dataflow.pipelines.streaming.utils.matching_policy import (
    BASELINE, POLICY_SCHEMA, MAX_POLICY_AGE_SECONDS, runtime_recipe, resolve_policy,
    parameters_for_claim, neighbouring_configurations, validated_parameters,
)
from dataflow.pipelines.streaming.utils.automatic_matching_tuner import (
    validate_reviewed_bundle, per_case_nonregressing, choose, evaluate_neighbours,
)
from dataflow.pipelines.streaming.transforms.live_refresh_store import RefreshStore, SupersededRefresh
from dataflow.pipelines.streaming.scripts.tune_matching_policy import reserve_experiment, publish_result

NOW = 10_000_000_000
PARAMS = {**BASELINE, "top_k": 10, "rerank_top_n": 4, "attribute_weight": 0.6}
HASH = "a" * 64


def learned_document(**updates):
    return {"schema": POLICY_SCHEMA, "revision": 2, "parameters": dict(PARAMS),
            "runtime_recipe": runtime_recipe(), "provenance": "reviewed_fictional_provider_evaluation",
            "reviewed_dataset": HASH, "instructions_sha256": HASH,
            "evaluated_at_us": NOW - 1, "valid_until_us": NOW + 10_000_000,
            **updates}


def snapshot(data):
    return SimpleNamespace(exists=bool(data), to_dict=lambda: data)


def reviewed_fixture(prefix):
    def record(uid, gender):
        return {"id": uid, "profile": {"id": uid, "gender": gender, "age": 30},
                "identity": {"status": "verified"}, "wali": {"status": "verified"},
                "questions": {"q": {"question": "Plans?", "answer": "Invented plan " + uid}}}
    return {"label_kind": "reviewed_fictional", "fixture_version": prefix, "cases": [
        {"id": f"{prefix}-case-{i}", "source": record(f"{prefix}-source-{i}", "female"),
         "candidates": [record(f"{prefix}-candidate-{i}", "male")],
         "grades": {f"{prefix}-candidate-{i}": 2}, "blocked": [], "explicit_conflicts": []}
        for i in range(30)
    ]}


def reviewed_bundle():
    return {"schema": 1, "data_kind": "reviewed_fictional", "approved": True,
            "reviewer_ids": ["reviewer-a", "reviewer-b"], "reviewed_at_us": NOW,
            "development": reviewed_fixture("dev"), "holdout": reviewed_fixture("test")}


def result(parameters, **updates):
    return {"parameters": parameters, "promote": True, "hard_failure": False,
            "incumbent_validated": True, "decision": "promote_validated_neighbour", **updates}


class MatchingPolicyTests(unittest.TestCase):
    def test_learned_snapshot_and_all_fallbacks(self):
        learned = resolve_policy(learned_document(), NOW)
        self.assertEqual(learned["parameters"], PARAMS)
        self.assertEqual(learned["revision"], 2)
        for bad in (
            None,
            learned_document(valid_until_us=NOW),
            learned_document(revoked=True),
            learned_document(runtime_recipe="other"),
            learned_document(provenance="synthetic"),
            learned_document(parameters={**PARAMS, "top_k": 500}),
            learned_document(parameters={**PARAMS, "attribute_weight": float("nan")}),
            learned_document(evaluated_at_us=NOW + 1),
        ):
            with self.subTest(bad=bad):
                fallback = resolve_policy(bad, NOW)
                self.assertEqual(fallback["parameters"], BASELINE)
                self.assertEqual(fallback["revision"], 0)
                self.assertNotEqual(fallback["key"], learned["key"])

    def test_claim_pins_parameters_and_revision(self):
        args = SimpleNamespace(top_k=20, rerank_top_n=10)
        claim = {"matching_policy": resolve_policy(learned_document(), NOW)}
        self.assertEqual(parameters_for_claim(claim, args), PARAMS)
        self.assertEqual(parameters_for_claim({}, args), BASELINE)
        revalidated = resolve_policy(learned_document(valid_until_us=NOW + 20_000_000), NOW)
        self.assertEqual(revalidated["key"], claim["matching_policy"]["key"])
        self.assertNotEqual(resolve_policy(learned_document(revision=3), NOW)["key"],
                            revalidated["key"])

    def test_neighbourhood_is_progressive_and_bounded(self):
        configurations = list(neighbouring_configurations(PARAMS))
        self.assertEqual(configurations[0], {"name": "baseline", **PARAMS})
        for config in configurations:
            parameters = validated_parameters({key: value for key, value in config.items() if key != "name"})
            self.assertLessEqual(sum(parameters[k] != PARAMS[k] for k in PARAMS), 1)
        self.assertIn(5, [c["top_k"] for c in configurations])
        self.assertIn(20, [c["top_k"] for c in configurations])

    def test_reviewed_feed_requires_provenance_and_disjoint_material(self):
        bundle = reviewed_bundle()
        _, _, _, keys = validate_reviewed_bundle(bundle, NOW)
        self.assertEqual(len(keys), 60)
        renamed = copy.deepcopy(bundle)
        renamed["holdout"]["fixture_version"] = "renamed"
        self.assertEqual(validate_reviewed_bundle(renamed, NOW)[3], keys)
        for invalid in ({**bundle, "approved": False}, {**bundle, "reviewer_ids": ["a", "a"]}):
            with self.assertRaises(ValueError):
                validate_reviewed_bundle(invalid, NOW)
        duplicate = copy.deepcopy(bundle)
        duplicate["holdout"]["cases"][0]["source"]["questions"] = bundle["development"]["cases"][0]["source"]["questions"]
        with self.assertRaisesRegex(ValueError, "material overlaps"):
            validate_reviewed_bundle(duplicate, NOW)

    def test_synthetic_models_cannot_authorize_promotion(self):
        with self.assertRaisesRegex(ValueError, "actual model"):
            evaluate_neighbours({}, {}, SimpleNamespace(model_info={"mode": "lexical_smoke_doubles"}), PARAMS, 20)

    def test_individual_regression_cannot_be_hidden_by_average(self):
        case = {"retrieval_recall": 1.0, "recall_at_k": 1.0, "ndcg_at_k": 1.0,
                "conflict_at_1": False, "retrieval_hard_violations": 0, "ranking_hard_violations": 0}
        baseline = {"configuration": {"name": "baseline"}, "hard_violations": 0,
                    "ndcg": 0.8, "recall": 1.0, "retrieval_recall": 1.0, "precision": 0.5,
                    "conflicts_at_1": 0, "reranked_pairs": 10, "vector_queries": 10,
                    "case_metrics": {"a": case}}
        candidate = {**baseline, "configuration": {"name": "cheaper"}, "reranked_pairs": 7,
                     "case_metrics": {"a": {**case, "ndcg_at_k": 0.9}}}
        self.assertFalse(per_case_nonregressing(candidate, baseline))
        self.assertEqual(choose([baseline, candidate]), baseline)
        self.assertEqual(choose([baseline, {**candidate, "case_metrics": baseline["case_metrics"]}])["configuration"]["name"], "cheaper")

    def test_consumed_holdout_is_not_retried(self):
        from google.cloud import firestore
        db, store, tx = MagicMock(), MagicMock(), MagicMock()
        db.transaction.return_value = tx
        db.collection.return_value.document.return_value.get.return_value = snapshot({"used": True})
        with patch.object(firestore, "transactional", lambda fn: fn):
            self.assertIsNone(reserve_experiment(db, store, HASH, ["consumed"], "attempt"))
        tx.create.assert_not_called()

    def test_atomic_promotion_and_superseded_experiment(self):
        from google.cloud import firestore
        db, tx, store = MagicMock(), MagicMock(), MagicMock()
        db.transaction.return_value = tx
        store.matching_recipe = runtime_recipe()
        old = resolve_policy(learned_document(), NOW)
        store.matching_policy.return_value = old
        store.matching_policy_ref.return_value.get.return_value = snapshot(learned_document())
        with patch.object(firestore, "transactional", lambda fn: fn):
            status = publish_result(db, store, "attempt", HASH, old, 2,
                                    result({**PARAMS, "top_k": 5}), HASH, NOW)
            self.assertEqual(status, "promote_validated_neighbour")
            document = tx.set.call_args.args[1]
            self.assertEqual(document["revision"], 3)
            self.assertEqual(document["parameters"]["top_k"], 5)
            self.assertEqual(resolve_policy(document, NOW)["revision"], 3)
            tx.reset_mock()
            store.matching_policy.return_value = resolve_policy(learned_document(revision=3), NOW)
            self.assertEqual(publish_result(db, store, "attempt", HASH, old, 2,
                                           result(PARAMS), HASH, NOW), "superseded")
            tx.set.assert_not_called()

    def test_failed_evaluation_never_publishes(self):
        from google.cloud import firestore
        db, tx, store = MagicMock(), MagicMock(), MagicMock()
        db.transaction.return_value = tx
        old = resolve_policy(learned_document(), NOW)
        store.matching_policy.return_value = old
        store.matching_policy_ref.return_value.get.return_value = snapshot(learned_document())
        with patch.object(firestore, "transactional", lambda fn: fn):
            status = publish_result(db, store, "attempt", HASH, old, 2,
                                    result(PARAMS, hard_failure=True), HASH, NOW)
        self.assertEqual(status, "blocked_hard_violations")
        tx.set.assert_not_called()

    def test_finish_rejects_changed_policy_without_publication(self):
        from google.cloud import firestore
        db, tx = MagicMock(), MagicMock()
        db.transaction.return_value = tx
        store = RefreshStore(db)
        store.assert_claim = MagicMock()
        store.active_ref = MagicMock()
        store.active_ref.return_value.get.return_value = snapshot({"generationId": "active"})
        store.catalog_ref = MagicMock()
        store.catalog_ref.return_value.get.return_value = snapshot({"revision": 3})
        store.matching_policy = MagicMock(return_value=resolve_policy(learned_document(revision=3), NOW))
        claim = {"user": "u", "attempt_id": "attempt", "source": {"versions": ["current"]},
                 "matching_policy": resolve_policy(learned_document(), NOW)}
        with patch.object(firestore, "transactional", lambda fn: fn):
            with self.assertRaisesRegex(SupersededRefresh, "policy changed"):
                store.finish(claim, {"generationId": "active"}, 3, {}, {"matches": []}, None)
        tx.set.assert_not_called()


    def test_batch_sizes_learn_throughput_and_stay_inside_request_cap(self):
        from dataflow.pipelines.streaming.utils.adaptive_batching import AdaptiveBatchSize
        learner = AdaptiveBatchSize((10, 25, 50), sample_min=2)
        self.assertEqual(learner.choose(200), 50)
        for size, seconds in ((10, 2.0), (25, 0.5), (50, 2.0)):
            for _ in range(2):
                learner.observe(size, seconds, True)
        self.assertEqual(learner.choose(200), 25)
        self.assertEqual(learner.choose(7), 7)
        learner.observe(50, 3.0, False)
        self.assertLessEqual(learner.choose(200), 25)
        self.assertEqual(learner.cap, 25)
        for _ in range(3):
            learner.observe(25, 0.5, True)
        self.assertEqual(learner.cap, 50)

    def test_batching_covers_every_item_once_and_propagates_errors(self):
        from dataflow.pipelines.streaming.utils.adaptive_batching import AdaptiveBatchSize
        learner = AdaptiveBatchSize((10, 25, 50))
        observed = []
        rows = list(range(137))
        def request(batch):
            observed.extend(batch)
            return len(batch)
        batches = list(learner.execute(rows, request))
        self.assertEqual(observed, rows)
        self.assertEqual(sum(count for _, count in batches), len(rows))
        self.assertTrue(all(len(batch) <= 50 for batch, _ in batches))
        failed = AdaptiveBatchSize((10, 25, 50))
        called = []
        def broken(batch):
            called.append(batch)
            raise RuntimeError("fictional request failure")
        with self.assertRaisesRegex(RuntimeError, "fictional request failure"):
            list(failed.execute(rows, broken))
        self.assertEqual(len(called), 1)
        self.assertLess(failed.cap, 50)


if __name__ == "__main__":
    unittest.main()
