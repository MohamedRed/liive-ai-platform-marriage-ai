from __future__ import annotations

import importlib

from .support import read


class MatchEligibilityChecks:
    def test_delayed_matching_uses_authenticated_http_task_to_publish_pubsub(self):
        source = read("dataflow/pipelines/streaming/transforms/scheduling.py")

        self.assertNotIn("PubsubTarget", source)
        self.assertIn("pubsub.googleapis.com/v1/{pubsub_topic_path}:publish", source)
        self.assertIn("OAuthToken", source)
        self.assertIn("OidcToken", source)
        self.assertIn("service_account_email", source)
        self.assertIn("with_outputs(ScheduleDelayedMatchingDoFn.ERROR_TAG", source)
        self.assertIn("with_outputs(HandleMatchActionsDoFn.ERROR_TAG", source)

    def test_matching_branch_only_embeds_verified_processed_profiles(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        profile_processing_source = read("dataflow/pipelines/streaming/transforms/profile_processing.py")

        self.assertIn("ParseAnswerToStatements", streaming_source)
        self.assertIn("processed_profile_data  # verified profiles only", streaming_source)
        self.assertNotIn("parsed_event_data  # Use parsed_event_data directly. Input: {'user_id', 'question_id', 'question_text', 'answer_text', ...}", streaming_source)
        self.assertIn("'question_id': event_dict.get('question_id')", profile_processing_source)
        self.assertIn("'answer_text': event_dict.get('answer_text')", profile_processing_source)
        self.assertIn("'question_text': event_dict.get('question_text')", profile_processing_source)

    def test_profile_processing_errors_are_tagged_and_written_to_dlq(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        profile_processing_source = read("dataflow/pipelines/streaming/transforms/profile_processing.py")

        self.assertIn("FetchProfileDoFn.OUTPUT_ERROR_TAG", profile_processing_source)
        self.assertIn("ValidateProfileDoFn.OUTPUT_ERROR_TAG", profile_processing_source)
        self.assertIn("FetchProfiles" , profile_processing_source)
        self.assertIn(".with_outputs(FetchProfileDoFn.OUTPUT_ERROR_TAG, main='main')", profile_processing_source)
        self.assertIn(".with_outputs(ValidateProfileDoFn.OUTPUT_ERROR_TAG, main='main')", profile_processing_source)
        self.assertIn("FlattenProfileProcessingErrors", profile_processing_source)
        self.assertIn("processed_profile_results =", streaming_source)
        self.assertIn("processed_profile_results.error | \"DLQ_ProfileProcessingErrors\" >> dlq_sink(\"ProfileProcessingErrors\")", streaming_source)
        self.assertIn("processed_profile_data = processed_profile_results.main", streaming_source)
        self.assertNotIn("raise\n", profile_processing_source)

    def test_profile_processing_setup_failures_are_tagged_not_generic(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        profile_processing_source = read("dataflow/pipelines/streaming/transforms/profile_processing.py")

        for class_name in ("FetchProfileDoFn", "ValidateProfileDoFn"):
            self.assertIn(f"class {class_name}", profile_processing_source)
            self.assertIn(f"{class_name}.OUTPUT_ERROR_TAG", profile_processing_source)
            self.assertIn(f"{class_name} setup failed", profile_processing_source)

        self.assertIn("setup_error_message", profile_processing_source)
        self.assertIn("error_message = self.setup_error_message or \"FetchProfileDoFn setup failed\"", profile_processing_source)
        self.assertIn("error_message = self.setup_error_message or \"ValidateProfileDoFn setup failed\"", profile_processing_source)
        self.assertIn("raise RuntimeError(error_message)", profile_processing_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", profile_processing_source)
        self.assertIn(".with_outputs(FetchProfileDoFn.OUTPUT_ERROR_TAG, main='main')", profile_processing_source)
        self.assertIn(".with_outputs(ValidateProfileDoFn.OUTPUT_ERROR_TAG, main='main')", profile_processing_source)
        self.assertIn("processed_profile_results.error | \"DLQ_ProfileProcessingErrors\" >> dlq_sink(\"ProfileProcessingErrors\")", streaming_source)
        self.assertNotIn("FetchProfileDoFn Firestore client setup failed", profile_processing_source)
        self.assertNotIn("ValidateProfileDoFn Firestore client setup failed", profile_processing_source)
        self.assertNotIn("FetchProfileDoFn: Firestore client not initialized", profile_processing_source)
        self.assertNotIn("ValidateProfileDoFn: Firestore client not initialized", profile_processing_source)
        self.assertNotIn("Firestore client not available for verification check", profile_processing_source)

    def test_match_hard_filters_reject_ineligible_candidates_even_with_high_score(self):
        eligibility = importlib.import_module("dataflow.pipelines.streaming.transforms.eligibility")

        triggering_profile = {
            "id": "u1",
            "gender": "female",
            "lookingFor": ["male"],
            "age": 30,
            "preferences": {"ageRange": {"min": 28, "max": 38}},
            "blockedUserIds": [],
            "userMetadata": {"acceptedTerms": True},
        }
        valid_candidate = {
            "id": "u2",
            "gender": "male",
            "lookingFor": ["female"],
            "age": 33,
            "userMetadata": {"acceptedTerms": True},
        }
        wrong_gender_candidate = {**valid_candidate, "id": "u3", "gender": "female"}
        blocked_candidate = {**valid_candidate, "id": "u4", "blockedUserIds": ["u1"]}
        non_discoverable_candidate = {**valid_candidate, "id": "u5", "privacy": {"discoverable": False}}
        private_visibility_candidate = {**valid_candidate, "id": "u6", "privacy": {"profileVisibility": "private"}}
        paused_triggering_profile = {**triggering_profile, "matching": {"paused": True}}
        unverified_identity = {"status": "pending"}
        verified = {"status": "verified"}

        self.assertTrue(eligibility.is_candidate_hard_eligible(triggering_profile, valid_candidate, verified, verified))
        self.assertFalse(eligibility.is_candidate_hard_eligible(triggering_profile, wrong_gender_candidate, verified, verified))
        self.assertFalse(eligibility.is_candidate_hard_eligible(triggering_profile, blocked_candidate, verified, verified))
        self.assertFalse(eligibility.is_candidate_hard_eligible(triggering_profile, non_discoverable_candidate, verified, verified))
        self.assertFalse(eligibility.is_candidate_hard_eligible(triggering_profile, private_visibility_candidate, verified, verified))
        self.assertFalse(eligibility.is_candidate_hard_eligible(paused_triggering_profile, valid_candidate, verified, verified))
        self.assertFalse(eligibility.build_match_metadata(non_discoverable_candidate)["is_matchable"])
        self.assertFalse(eligibility.is_candidate_hard_eligible(triggering_profile, valid_candidate, unverified_identity, verified))

    def test_embedding_and_pinecone_query_carry_hard_filter_metadata(self):
        embedding_source = read("dataflow/pipelines/streaming/transforms/embedding.py")
        pinecone_source = read("dataflow/pipelines/streaming/transforms/pinecone_ops.py")
        scoreboard_source = read("dataflow/pipelines/streaming/transforms/scoreboard.py")

        self.assertIn("build_match_metadata", embedding_source)
        self.assertIn("build_pinecone_hard_filter", pinecone_source)
        self.assertIn("is_candidate_hard_eligible", scoreboard_source)
        self.assertIn("candidate_identity_verification_coll", scoreboard_source)
        self.assertIn("candidate_wali_verification_coll", scoreboard_source)

    def test_lying_score_setup_failures_are_tagged_not_raised(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        reranking_source = read("dataflow/pipelines/streaming/transforms/reranking.py")

        self.assertIn("class CalculateLyingScoreDoFn", reranking_source)
        self.assertIn("class UpdateLyingScoreDoFn", reranking_source)
        self.assertGreaterEqual(reranking_source.count("OUTPUT_ERROR_TAG = 'error'"), 2)
        self.assertIn("setup_error_message", reranking_source)
        self.assertIn("CalculateLyingScoreDoFn setup failed", reranking_source)
        self.assertIn("UpdateLyingScoreDoFn setup failed", reranking_source)
        self.assertIn("error_message = self.setup_error_message or \"CalculateLyingScoreDoFn setup failed\"", reranking_source)
        self.assertIn("error_message = self.setup_error_message or \"UpdateLyingScoreDoFn setup failed\"", reranking_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", reranking_source)
        self.assertIn(".with_outputs(CalculateLyingScoreDoFn.OUTPUT_ERROR_TAG, main='main')", streaming_source)
        self.assertIn(".with_outputs(UpdateLyingScoreDoFn.OUTPUT_ERROR_TAG, main='main')", streaming_source)
        self.assertIn("lying_score_errors | \"DLQ_LyingScoreErrors\" >> dlq_sink(\"LyingScoreErrors\")", streaming_source)
        self.assertIn("update_lying_score_errors | \"DLQ_UpdateLyingScoreErrors\" >> dlq_sink(\"UpdateLyingScoreErrors\")", streaming_source)
        self.assertNotIn("Failed CalculateLyingScoreDoFn setup: {e}", reranking_source)
        self.assertNotIn("Failed UpdateLyingScoreDoFn setup: {e}", reranking_source)
        self.assertNotIn("raise\n\n    def process(self, element):", reranking_source)
        self.assertNotIn("Setup failed for CalculateLyingScoreDoFn", reranking_source)
        self.assertNotIn("Setup failed for UpdateLyingScoreDoFn", reranking_source)

    def test_cross_encoder_setup_failures_are_tagged_not_raised(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        reranking_source = read("dataflow/pipelines/streaming/transforms/reranking.py")

        self.assertIn("class CrossEncodeDoFn", reranking_source)
        self.assertIn("CrossEncodeDoFn.OUTPUT_ERROR_TAG", reranking_source)
        self.assertIn("CrossEncodeDoFn setup failed", reranking_source)
        self.assertIn("error_message = self.setup_error_message or \"CrossEncodeDoFn setup failed\"", reranking_source)
        self.assertIn("partial_profile_fetch_errors = []", reranking_source)
        self.assertIn("partial_profile_fetch_error_message = f\"CrossEncodeDoFn summary fetch failed", reranking_source)
        self.assertIn("'partial_profile_fetch_failure': True", reranking_source)
        self.assertIn("'profile_role': 'triggering_user'", reranking_source)
        self.assertIn("'profile_role': 'candidate'", reranking_source)
        self.assertIn("CrossEncodeDoFn candidate profile text unavailable", reranking_source)
        self.assertIn("'fallback_cross_encoder_score': -1.0", reranking_source)
        self.assertIn("'partial_profile_text_failure': True", reranking_source)
        self.assertIn("for partial_profile_fetch_error in partial_profile_fetch_errors:", reranking_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, partial_profile_fetch_error)", reranking_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", reranking_source)
        self.assertIn(".with_outputs(CrossEncodeDoFn.OUTPUT_ERROR_TAG, main='main')", reranking_source)
        self.assertIn("cross_encoded_candidates_results.error | \"DLQ_CrossEncodeErrors\" >> dlq_sink(\"CrossEncodeErrors\")", streaming_source)
        self.assertNotIn("Failed CrossEncodeDoFn setup: {e}", reranking_source)
        self.assertNotIn("raise # Critical setup failure", reranking_source)
        self.assertNotIn("\"error_message\": \"DoFn not initialized\"", reranking_source)
        self.assertNotIn("# Do not increment profile_fetch_error_counter here yet, as fallback might succeed.", reranking_source)

    def test_llm_reranker_setup_failures_are_tagged_not_raised(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        reranking_source = read("dataflow/pipelines/streaming/transforms/reranking.py")

        self.assertIn("class RerankMatchesDoFn", reranking_source)
        self.assertIn("RerankMatchesDoFn.OUTPUT_ERROR_TAG", reranking_source)
        self.assertIn("RerankMatchesDoFn setup failed", reranking_source)
        self.assertIn("error_message = self.setup_error_message or \"RerankMatchesDoFn setup failed\"", reranking_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", reranking_source)
        self.assertIn("partial_rerank_profile_fetch_errors = []", reranking_source)
        self.assertIn("'partial_profile_fetch_failure': True", reranking_source)
        self.assertIn("'profile_role': 'candidate'", reranking_source)
        self.assertIn("'fallback_ai_score': 0", reranking_source)
        self.assertIn("partial_rerank_llm_errors = []", reranking_source)
        self.assertIn("'partial_llm_rerank_failure': True", reranking_source)
        self.assertIn("'fallback_ai_score': ai_score", reranking_source)
        self.assertIn("'fallback_suggested_questions': suggested_questions", reranking_source)
        self.assertIn("for partial_rerank_profile_fetch_error in partial_rerank_profile_fetch_errors:", reranking_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, partial_rerank_profile_fetch_error)", reranking_source)
        self.assertIn("for partial_rerank_llm_error in partial_rerank_llm_errors:", reranking_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, partial_rerank_llm_error)", reranking_source)
        self.assertNotIn("return 0, [] \n", reranking_source)
        self.assertNotIn("return 0, []\n", reranking_source)
        self.assertIn(".with_outputs(RerankMatchesDoFn.OUTPUT_ERROR_TAG, main='main')", reranking_source)
        self.assertIn("reranked_matches_data_results.error | \"DLQ_LLMRerankingErrors\" >> dlq_sink(\"LLMRerankingErrors\")", streaming_source)
        self.assertNotIn("Failed RerankMatchesDoFn setup: {e}", reranking_source)
        self.assertNotIn("raise RuntimeError(\"Setup failed for RerankMatchesDoFn\")", reranking_source)
        self.assertNotIn("Failed to read PDF instructions", reranking_source)
        self.assertNotIn("raise\n\n    def _fetch_profile", reranking_source)
