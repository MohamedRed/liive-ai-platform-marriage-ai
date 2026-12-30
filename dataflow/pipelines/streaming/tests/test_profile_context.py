import unittest
from types import SimpleNamespace

from ..utils.embedding_models import INDEX_DIMENSIONS, embedding_usage, indexed_embedding
from ..utils.incremental_refresh import answer_fingerprint, embedding_recipe, previous_answer_entries, retrieval_context
from ..utils.matching_policy import (
    BASELINE, legacy_parameters, legacy_runtime_recipe, neighbouring_configurations, resolve_policy,
)
from ..utils.profile_context import pair_context, profile_text


SMALL = "text-embedding-3-small"
LARGE = "text-embedding-3-large"


class ProfileContextTests(unittest.TestCase):
    def test_selection_is_pair_specific_and_preserves_entire_answers(self):
        source = {"questions": {letter: {"question": letter, "answer": letter * 80} for letter in "abcd"}}
        cache = [{"questionId": q, "vectorIds": [q]} for q in "abcd"]
        candidate = {"source": source, "active": {"answerCache": cache}}
        hits = [{"sourceVectorId": "s1", "targetVectorId": "d", "weightedScore": -0.9},
                {"sourceVectorId": "s2", "targetVectorId": "a", "weightedScore": 0.8}]
        left, right = pair_context(source, candidate, {"s1": "c", "s2": "b"}, hits, 2)
        self.assertEqual(left, "Q: b\nA: " + "b"*80 + "\nQ: c\nA: " + "c"*80)
        self.assertEqual(right, "Q: a\nA: " + "a"*80 + "\nQ: d\nA: " + "d"*80)
        self.assertEqual(profile_text(source).count("Q: "), 4)
        self.assertEqual(pair_context(source, candidate, {"s1": "c", "s2": "b"}, hits[::-1], 2),
                         (left, right))

    def test_embedding_spaces_and_query_and_answer_caches_are_isolated(self):
        response = SimpleNamespace(model=SMALL, data=[SimpleNamespace(embedding=[1.0] * 1536)],
                                   usage=SimpleNamespace(prompt_tokens=100))
        vector = indexed_embedding(response, SMALL)
        self.assertEqual(len(vector), INDEX_DIMENSIONS)
        self.assertEqual(vector[:1536], response.data[0].embedding)
        self.assertEqual(set(vector[1536:]), {0.0})
        self.assertAlmostEqual(embedding_usage(response, SMALL, 0.1)["estimated_usd"], 0.000002)
        with self.assertRaises(ValueError):
            indexed_embedding(response, LARGE)
        response.data[0].embedding = [1.0]
        with self.assertRaises(ValueError):
            indexed_embedding(response, SMALL)
        fp = answer_fingerprint("u", "q", "Q", "A")
        self.assertNotEqual(fp, answer_fingerprint("u", "q", "Q", "A", model=SMALL))
        old = {"eligible": True, "embeddingRecipe": embedding_recipe(), "vectorIds": ["v"],
               "answerCache": [{"questionId": "q", "fingerprint": fp, "vectorIds": ["v"]}]}
        self.assertEqual(previous_answer_entries(old, model=SMALL), {})
        query = dict(index="idx", namespace="ns", top_k=10, preference_weight=1, attribute_weight=0.4)
        self.assertNotEqual(retrieval_context({}, **query), retrieval_context({}, model=SMALL, **query))

    def test_valid_v2_policy_keeps_its_learned_values(self):
        old = {**legacy_parameters(BASELINE), "top_k": 15}
        document = {"schema": 2, "runtime_recipe": legacy_runtime_recipe(), "parameters": old,
                    "revision": 8, "reviewed_dataset": "a" * 64, "instructions_sha256": "b" * 64,
                    "provenance": "reviewed_fictional_provider_evaluation",
                    "evaluated_at_us": 1, "valid_until_us": 3}
        upgraded = resolve_policy(document, 2)
        self.assertEqual(upgraded["parameters"], {**BASELINE, "top_k": 15})
        self.assertEqual(upgraded["revision"], 8)
        self.assertEqual(resolve_policy({**document, "runtime_recipe": "wrong"}, 2)["revision"], 0)
        self.assertEqual(resolve_policy(document, 3)["revision"], 0)
        arms = list(neighbouring_configurations(upgraded["parameters"]))
        self.assertTrue(any(arm["embedding_model"] == SMALL for arm in arms))
        self.assertTrue(any(arm["rerank_context_answers"] == 2 for arm in arms))
