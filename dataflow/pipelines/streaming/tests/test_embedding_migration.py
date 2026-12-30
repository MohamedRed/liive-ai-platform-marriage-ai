import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from google.cloud import firestore

from ..scripts.compare_matching_configurations import FIXTURE, HOLDOUT
from ..transforms.live_refresh_store import RefreshStore, SupersededRefresh
from ..utils.automatic_matching_tuner import evaluate_neighbours, measured_gain
from ..utils.compatibility_benchmark import smoke_models, run_benchmark, lexical_vector
from ..utils.incremental_refresh import embedding_recipe
from ..utils.matching_policy import BASELINE
from .test_profile_context import LARGE, SMALL


def snapshot(data, **kwargs):
    return SimpleNamespace(exists=True, to_dict=lambda: data, **kwargs)


class EmbeddingMigrationTests(unittest.TestCase):
    def test_catalogue_defers_matches_until_all_current_candidates_are_ready(self):
        store = RefreshStore(MagicMock())
        store.catalog_ref = MagicMock()
        store.catalog_ref.return_value.get.return_value = snapshot({"revision": 4})
        store.source = MagicMock(return_value={"eligible": True, "versions": ["current"]})
        docs = store.db.collection.return_value.limit.return_value.stream
        manifest = {"eligible": True, "sourceVersions": ["current"], "vectorIds": ["v"]}
        old, new = embedding_recipe(LARGE), embedding_recipe(SMALL)
        first = snapshot({**manifest, "embeddingRecipe": new}, id="first")
        docs.return_value = [first, snapshot({**manifest, "embeddingRecipe": old}, id="second")]
        with self.assertRaisesRegex(SupersededRefresh, "migration"):
            store.candidate_snapshot("source", new)
        self.assertEqual(store.candidate_snapshot("source", new, include_candidates=False), (4, {}))
        docs.return_value = [first, snapshot({**manifest, "embeddingRecipe": new}, id="second")]
        revision, ready = store.candidate_snapshot("source", new)
        self.assertEqual((revision, set(ready)), (4, {"first", "second"}))

    def test_replaced_policy_cannot_activate_staged_vectors(self):
        store, tx = RefreshStore(MagicMock()), MagicMock()
        store.db.transaction.return_value = tx
        store.assert_claim = MagicMock()
        store.matching_policy = MagicMock(return_value={"key": "successor"})
        claim = {"user": "u", "attempt_id": "old", "matching_policy": {"key": "previous", "parameters": BASELINE}}
        with patch.object(firestore, "transactional", lambda fn: fn):
            with self.assertRaisesRegex(SupersededRefresh, "before vector activation"):
                store.activate_vectors(claim, ["v"])
        tx.set.assert_not_called()

    def test_selected_context_reaches_only_the_llm(self):
        fixture = json.loads(FIXTURE.read_text())
        fixture["cases"] = fixture["cases"][:1]
        for record in [fixture["cases"][0]["source"], *fixture["cases"][0]["candidates"]]:
            record["questions"]["extra"] = {"question": "Favourite activity?", "answer": "Cooking."}
        models = smoke_models()
        predictor = models.cross.cross_encoder_model
        predictor.predict = MagicMock(wraps=predictor.predict)
        rank = models.reranker._get_compatibility_score_and_questions
        models.reranker._get_compatibility_score_and_questions = MagicMock(wraps=rank)
        run_benchmark(fixture, models, rerank_context_answers=2)
        pairs = predictor.predict.call_args.args[0]
        self.assertTrue(all(text.count("Q: ") == 3 for pair in pairs for text in pair))
        calls = models.reranker._get_compatibility_score_and_questions.call_args_list
        self.assertGreater(len(calls), 0)
        self.assertTrue(all(text.count("Q: ") == 2 for call in calls for text in call.args[:2]))

    def test_fewer_rerank_calls_alone_cannot_trigger_an_index_rebuild(self):
        old = {"configuration": {"embedding_model": LARGE}, "conflicts_at_1": 0,
               "ndcg": 1.0, "recall": 1.0, "retrieval_recall": 1.0, "reranked_pairs": 10,
               "embedding_estimated_usd": 1.0, "rerank_estimated_usd": 2.0}
        candidate = {**old, "configuration": {"embedding_model": SMALL}, "reranked_pairs": 6}
        self.assertFalse(measured_gain(candidate, old))
        self.assertFalse(measured_gain({**candidate, "embedding_estimated_usd": 0.5, "rerank_estimated_usd": 3.0}, old))
        self.assertTrue(measured_gain({**candidate, "embedding_estimated_usd": 0.5}, old))

    def test_measured_embedding_saving_must_repeat_on_holdout(self):
        development, holdout = [json.loads(path.read_text()) for path in (FIXTURE, HOLDOUT)]
        for fixture in (development, holdout):
            fixture["label_kind"] = "reviewed_fictional"  # Exercise the controller with test doubles.
        models = smoke_models()
        models.model_info["mode"] = "provider_models"
        models.reranker.last_request_metrics = {"input_tokens": 10, "output_tokens": 10,
            "estimated_uncached_usd": 0.01, "elapsed_seconds": 0.1, "served_model": "fixture"}
        holdout_marker = "holdout text: "
        for case in holdout["cases"]:
            for record in [case["source"], *case["candidates"]]:
                for qa in record["questions"].values():
                    qa["answer"] = holdout_marker + qa["answer"]
        cheap_on_holdout = True

        def embed(text, *, model):
            cheap = model == SMALL and (cheap_on_holdout or holdout_marker not in text)
            models.embedder.last_request_metrics = {"input_tokens": 10, "served_model": model,
                                                    "elapsed_seconds": 0.1, "estimated_usd": 0.01 if cheap else 0.1}
            return lexical_vector(text)

        models.embedder._get_embedding = embed
        arms = [{"name": "baseline", **BASELINE}, {"name": "small", **BASELINE, "embedding_model": SMALL}]
        with patch("dataflow.pipelines.streaming.utils.automatic_matching_tuner.neighbouring_configurations",
                   return_value=arms):
            result = evaluate_neighbours(development, holdout, models, BASELINE, 1000)
            self.assertTrue(result["promote"])
            self.assertEqual(result["parameters"]["embedding_model"], SMALL)
            cheap_on_holdout = False
            result = evaluate_neighbours(development, holdout, models, BASELINE, 1000)
            self.assertFalse(result["promote"])
            self.assertEqual(result["parameters"]["embedding_model"], LARGE)
