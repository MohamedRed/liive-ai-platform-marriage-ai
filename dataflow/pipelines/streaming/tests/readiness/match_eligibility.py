from __future__ import annotations

import importlib

from .support import read, read_graph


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
        streaming_source = read_graph()
        profile_processing_source = read("dataflow/pipelines/streaming/transforms/profile_processing.py")

        self.assertIn("ParseAnswerToStatements", streaming_source)
        self.assertIn("processed_profile_data  # verified profiles only", streaming_source)
        self.assertNotIn("parsed_event_data  # Use parsed_event_data directly. Input: {'user_id', 'question_id', 'question_text', 'answer_text', ...}", streaming_source)
        self.assertIn("current_member(self.db", profile_processing_source)
        self.assertIn('source["questions"].get(question_id)', profile_processing_source)
        self.assertIn('if not source["eligible"]', profile_processing_source)
        self.assertIn('processed_profile_results.error | "DLQ_ProfileProcessingErrors"', streaming_source)

    def test_match_hard_filters_reject_ineligible_candidates_even_with_high_score(self):
        eligibility = importlib.import_module("dataflow.pipelines.streaming.transforms.eligibility")

        from ..test_network_source import preferences
        triggering_profile = {
            "id": "u1",
            "gender": "female",
            "lookingFor": ["male"],
            "age": 30,
            "ageUpperBound": 31,
            "preferences": {**preferences(), "ageRange": {"min": 28, "max": 38}},
            "blockedUserIds": [],
            "userMetadata": {"acceptedTerms": True},
        }
        valid_candidate = {
            "id": "u2",
            "gender": "male",
            "lookingFor": ["female"],
            "age": 33, "ageUpperBound": 34, "preferences": preferences(),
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
        scoreboard_source = read("dataflow/pipelines/streaming/transforms/scoreboard_candidates.py")

        self.assertIn("build_match_metadata", embedding_source)
        self.assertIn("build_pinecone_hard_filter", pinecone_source)
        self.assertIn("eligible_pair(source, current_member", scoreboard_source)
        self.assertNotIn(".limit(self.top_n)", scoreboard_source)

    def test_model_failures_route_to_stage_specific_sinks(self):
        graph = read_graph()
        self.assertIn('cross_encoded_candidates_results.error | "DLQ_CrossEncodeErrors"', graph)
        self.assertIn('reranked_matches_data_results.error | "DLQ_LLMRerankingErrors"', graph)
