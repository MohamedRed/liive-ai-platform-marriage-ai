from __future__ import annotations

import importlib

from .support import read


class ScoreNormalizationChecks:
    def test_pinecone_store_transform_uses_existing_store_class(self):
        source = read("dataflow/pipelines/streaming/transforms/pinecone_ops.py")

        self.assertIn("class StoreIndividualEmbeddingsDoFn", source)
        self.assertNotIn("StorePineconeEmbeddingDoFn", source)

    def test_lying_score_update_uses_concrete_user_info_collection_path(self):
        source = read("dataflow/pipelines/streaming/transforms/reranking.py")

        self.assertNotIn('collection(COLLECTIONS["USERS"])', source)
        self.assertIn('COLLECTIONS["USERS"]["USER_INFO"]', source)

    def test_ai_score_normalization_handles_0_to_100_and_0_to_1_inputs(self):
        scoring = importlib.import_module("dataflow.pipelines.streaming.transforms.scoring")

        self.assertIsNone(scoring.normalize_ai_score_to_unit(None))
        self.assertEqual(scoring.normalize_ai_score_to_unit(-5), 0.0)
        self.assertEqual(scoring.normalize_ai_score_to_unit(0), 0.0)
        self.assertEqual(scoring.normalize_ai_score_to_unit(0.85), 0.85)
        self.assertEqual(scoring.normalize_ai_score_to_unit(85), 0.85)
        self.assertEqual(scoring.normalize_ai_score_to_unit(100), 1.0)
        self.assertEqual(scoring.normalize_ai_score_to_unit(120), 1.0)

    def test_answer_parser_contract_uses_json_object_with_statements_array(self):
        source = read("dataflow/pipelines/streaming/transforms/answer_parsing.py")

        self.assertIn('"statements"', source)
        self.assertTrue(
            "parsed_payload.get('statements'" in source
            or 'parsed_payload.get("statements"' in source
        )
        self.assertIn("if not isinstance(parsed_statements, list)", source)

    def test_scoreboard_uses_idempotent_normalized_match_evidence_not_additive_increment(self):
        source = read("dataflow/pipelines/streaming/transforms/scoreboard.py")

        self.assertNotIn("Increment(", source)
        self.assertIn("stable_match_evidence_id", source)
        self.assertIn("collection('evidence')", source)
        self.assertIn("weighted_score", source)
        self.assertIn("calculate_candidate_compatibility_score", source)
        self.assertIn("'score': compatibility_score", source)
        self.assertIn("'compatibility_score': compatibility_score", source)
        self.assertIn("'total_evidence_score': float(total_score)", source)

    def test_scoreboard_scoring_helpers_are_deterministic_weighted_and_normalized(self):
        scoring = importlib.import_module("dataflow.pipelines.streaming.transforms.scoring")
        hit = {
            "triggering_user_id": "u1",
            "matched_user_id": "u2",
            "triggering_statement_id": "stmt-a",
            "matched_statement_id": "stmt-b",
            "match_type": "AP",
        }

        self.assertEqual(scoring.calculate_weighted_match_score(0.8, "AP"), 0.8)
        self.assertEqual(scoring.calculate_weighted_match_score(0.8, "PA"), 0.8)
        self.assertEqual(scoring.calculate_weighted_match_score(0.8, "AA"), 0.32000000000000006)
        self.assertIsNone(scoring.calculate_weighted_match_score(0.8, "UNKNOWN"))
        self.assertEqual(scoring.calculate_candidate_compatibility_score(1.8, 3), 0.6)
        self.assertEqual(scoring.calculate_candidate_compatibility_score(5.0, 2), 1.0)
        self.assertEqual(scoring.calculate_candidate_compatibility_score(-1.0, 2), 0.0)
        self.assertIsNone(scoring.calculate_candidate_compatibility_score(1.0, 0))
        self.assertEqual(
            scoring.stable_match_evidence_id(hit),
            scoring.stable_match_evidence_id(dict(reversed(list(hit.items())))),
        )

    def test_matching_pipeline_deletes_stale_question_vectors_before_embedding(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        pinecone_source = read("dataflow/pipelines/streaming/transforms/pinecone_ops.py")

        self.assertIn("DeleteStaleQuestionVectors", streaming_source)
        self.assertLess(
            streaming_source.index("DeleteStaleQuestionVectors"),
            streaming_source.index("GenerateStatementEmbeddings"),
        )
        self.assertIn("class DeleteStaleQuestionVectorsDoFn", pinecone_source)
        self.assertIn("self.index.delete", pinecone_source)
        self.assertIn("'original_question_id': str(question_id)", pinecone_source)
