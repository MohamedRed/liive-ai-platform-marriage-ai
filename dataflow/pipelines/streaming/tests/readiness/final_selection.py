from __future__ import annotations


from .support import REPO_ROOT, read, read_graph


class FinalSelectionChecks:
    def test_firestore_indexes_include_matching_production_queries(self):
        indexes = read("firestore.indexes.json")

        self.assertIn('"collectionGroup": "QA_EDIT_LOGS"', indexes)
        self.assertIn('"fieldPath": "userId"', indexes)
        self.assertIn('"fieldPath": "questionId"', indexes)
        self.assertIn('"fieldPath": "createdAt"', indexes)
        self.assertIn('"collectionGroup": "MATCHING_EVENT_OUTBOX"', indexes)
        self.assertIn('"fieldPath": "status"', indexes)

    def test_scoreboard_cleanup_removes_stale_question_evidence_before_reembedding(self):
        streaming_source = read_graph()
        scoreboard_source = "\n".join(read("dataflow/pipelines/streaming/transforms/" + file + ".py")
                                      for file in ("scoreboard", "scoreboard_candidates", "scoreboard_cleanup"))

        self.assertIn("DeleteStaleScoreboardEvidence", streaming_source)
        self.assertLess(
            streaming_source.index('| "DeleteStaleScoreboardEvidence"'),
            streaming_source.index('| "DeleteStaleQuestionVectors"'),
        )
        self.assertIn("class DeleteStaleScoreboardEvidenceDoFn", scoreboard_source)
        self.assertIn("triggering_original_question_id", scoreboard_source)
        self.assertIn("transaction.delete(evidence_ref", scoreboard_source)
        self.assertIn("transaction.delete(candidate_doc_ref", scoreboard_source)
        self.assertIn("_score_from_remaining_evidence_docs", scoreboard_source)

    def test_scoreboard_setup_failures_are_tagged_not_raised(self):
        streaming_source = read_graph()
        scoreboard_source = "\n".join(read("dataflow/pipelines/streaming/transforms/" + file + ".py")
                                      for file in ("scoreboard", "scoreboard_candidates", "scoreboard_cleanup"))

        for class_name in (
            "DeleteStaleScoreboardEvidenceDoFn",
            "UpdateScoreboardDoFn",
            "FetchTopCandidatesDoFn",
        ):
            self.assertIn(f"class {class_name}", scoreboard_source)
            self.assertIn(f"{class_name} setup failed", scoreboard_source)

        self.assertIn("setup_error_message", scoreboard_source)
        self.assertIn("error_message = self.setup_error_message or \"DeleteStaleScoreboardEvidenceDoFn setup failed\"", scoreboard_source)
        self.assertIn("error_message = self.setup_error_message or \"UpdateScoreboardDoFn setup failed\"", scoreboard_source)
        self.assertIn("error_message = self.setup_error_message or \"FetchTopCandidatesDoFn setup failed\"", scoreboard_source)
        self.assertIn("raise RuntimeError(error_message)", scoreboard_source)
        self.assertIn(".with_outputs(DeleteStaleScoreboardEvidenceDoFn.OUTPUT_ERROR_TAG, main='main')", scoreboard_source)
        self.assertIn(".with_outputs(UpdateScoreboardDoFn.OUTPUT_ERROR_TAG, main='main')", scoreboard_source)
        self.assertIn(".with_outputs(FetchTopCandidatesDoFn.OUTPUT_ERROR_TAG, main='main')", scoreboard_source)
        self.assertIn("stale_scoreboard_cleanup_results.error | \"DLQ_StaleScoreboardCleanupErrors\" >> dlq_sink(\"StaleScoreboardCleanupErrors\")", streaming_source)
        self.assertIn("scoreboard_update_results.error | \"DLQ_ScoreboardUpdateErrors\" >> dlq_sink(\"ScoreboardUpdateErrors\")", streaming_source)
        self.assertIn("top_candidates_for_reranking_results.error | \"DLQ_FetchTopCandidatesErrors\" >> dlq_sink(\"FetchCandidatesErrors\")", streaming_source)
        self.assertNotIn("Failed to initialize Firestore client in setup", scoreboard_source)
        self.assertNotIn("Firestore client failed to initialize", scoreboard_source)
        self.assertNotIn("Firestore client not initialized in process", scoreboard_source)
        self.assertNotIn("Firestore client not initialized in scoreboard cleanup", scoreboard_source)

    def test_scoreboard_candidate_fetch_dlqs_missing_triggering_profile(self):
        scoreboard_source = "\n".join(read("dataflow/pipelines/streaming/transforms/" + file + ".py")
                                      for file in ("scoreboard", "scoreboard_candidates", "scoreboard_cleanup"))

        self.assertIn('"error_message": "Triggering profile unavailable for candidate fetch"', scoreboard_source)
        self.assertIn('"triggering_user_id": triggering_user_id', scoreboard_source)
        self.assertIn('"operation": "fetch_triggering_profile"', scoreboard_source)
        self.assertIn('yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {', scoreboard_source)
        self.assertNotIn("triggering profile {triggering_user_id} not found or unavailable; skipping candidates", scoreboard_source)
        self.assertNotIn("yield (triggering_user_id, [])\n                return\n\n            self.logger.info(f\"Fetching top", scoreboard_source)

    def test_candidate_fetch_waits_for_successful_scoreboard_updates(self):
        streaming_source = read_graph()

        self.assertIn("scoreboard_update_results.main", streaming_source)
        self.assertIn("ExtractTriggeringUserIdAfterScoreboardUpdate", streaming_source)
        self.assertIn("DistinctTriggeringUsersAfterScoreboardUpdate", streaming_source)
        self.assertNotIn(
            "processed_profile_data\n            | \"ExtractTriggeringUserIdForScoreboardFetch\"",
            streaming_source,
        )
        self.assertLess(
            streaming_source.index('| "UpdateMatchScoreboard"'),
            streaming_source.index('| "ExtractTriggeringUserIdAfterScoreboardUpdate"'),
        )
        self.assertLess(
            streaming_source.index('| "ExtractTriggeringUserIdAfterScoreboardUpdate"'),
            streaming_source.index('| "FetchTopCandidatesFromScoreboard"'),
        )

    def test_scoreboard_update_trigger_user_extraction_errors_are_tagged(self):
        streaming_source = read_graph()
        extraction_path = REPO_ROOT / "dataflow/pipelines/streaming/transforms/scoreboard_update_input.py"
        self.assertTrue(extraction_path.exists(), "scoreboard update input transform must exist")
        extraction_source = extraction_path.read_text()

        self.assertIn("class ExtractTriggeringUserIdAfterScoreboardUpdateDoFn", extraction_source)
        self.assertIn("ExtractTriggeringUserIdAfterScoreboardUpdateDoFn.OUTPUT_ERROR_TAG", extraction_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", extraction_source)
        self.assertIn('"operation": "extract_triggering_user_after_scoreboard_update"', extraction_source)
        self.assertIn('"Missing triggering_user_id after scoreboard update"', extraction_source)
        self.assertIn('"element": element', extraction_source)
        self.assertIn("triggering_user_extraction_results.error | \"DLQ_ScoreboardTriggerUserExtractionErrors\" >> dlq_sink(\"ScoreboardTriggerUserExtractionErrors\")", streaming_source)
        self.assertIn("distinct_triggering_users = (\n        triggering_user_extraction_results.main", streaming_source)
        self.assertNotIn("beam.Map(lambda x: x['triggering_user_id'])", streaming_source)

    def test_final_match_eligibility_setup_failures_are_tagged_not_raised(self):
        streaming_source = read_graph()
        final_gate_source = read("dataflow/pipelines/streaming/transforms/final_eligibility.py")

        self.assertIn("class FinalMatchEligibilityGateDoFn", final_gate_source)
        self.assertIn("FinalMatchEligibilityGateDoFn.OUTPUT_ERROR_TAG", final_gate_source)
        self.assertIn("setup_error_message", final_gate_source)
        self.assertIn("FinalMatchEligibilityGateDoFn setup failed", final_gate_source)
        self.assertIn("error_message = self.setup_error_message or \"FinalMatchEligibilityGateDoFn setup failed\"", final_gate_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", final_gate_source)
        self.assertIn(".with_outputs(FinalMatchEligibilityGateDoFn.OUTPUT_ERROR_TAG, main=\"main\")", final_gate_source)
        self.assertIn("final_match_eligibility_results.error | \"DLQ_FinalMatchEligibilityErrors\" >> dlq_sink(\"FinalMatchEligibilityErrors\")", streaming_source)
        self.assertNotIn("Failed FinalMatchEligibilityGateDoFn setup", final_gate_source)
        self.assertNotIn("raise RuntimeError(f\"FinalMatchEligibilityGateDoFn Firestore setup failed", final_gate_source)
        self.assertNotIn("Firestore client not initialized in final eligibility gate", final_gate_source)

    def test_final_match_eligibility_dlqs_missing_triggering_profile(self):
        final_gate_source = read("dataflow/pipelines/streaming/transforms/final_eligibility.py")

        self.assertIn('"error_message": "Triggering profile unavailable for final eligibility gate"', final_gate_source)
        self.assertIn('"operation": "fetch_triggering_profile"', final_gate_source)
        self.assertIn('"triggering_user_id": user_id', final_gate_source)
        self.assertIn('"matches": matches', final_gate_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {", final_gate_source)
        self.assertNotIn('filtered_element = {**element, "matches": []}', final_gate_source)
        self.assertNotIn("yield filtered_element\n                return", final_gate_source)

    def test_final_selection_input_flatten_errors_are_tagged_not_inline_unchecked(self):
        streaming_source = read_graph()
        flatten_path = REPO_ROOT / "dataflow/pipelines/streaming/transforms/final_selection_input.py"
        self.assertTrue(flatten_path.exists(), "final selection input flatten transform must exist")
        flatten_source = flatten_path.read_text()

        self.assertIn("class FlattenFinalSelectionInputDoFn", flatten_source)
        self.assertIn("FlattenFinalSelectionInputDoFn.OUTPUT_ERROR_TAG", flatten_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", flatten_source)
        self.assertIn('"operation": "flatten_final_selection_input"', flatten_source)
        self.assertIn('"Invalid final selection grouped data"', flatten_source)
        self.assertIn('"Invalid candidates/history grouped payload"', flatten_source)
        self.assertIn('"user_id": user_id', flatten_source)
        self.assertIn('"element": element', flatten_source)
        self.assertIn("FlattenFinalSelectionInput", flatten_source)
        self.assertIn("flattened_input_results.error | \"DLQ_FlattenFinalSelectionInputErrors\" >> dlq_sink(\"FlattenFinalSelectionInputErrors\")", streaming_source)
        self.assertIn("flattened_input_for_final_selection = flattened_input_results.main", streaming_source)
        self.assertNotIn("class FlattenFinalSelectionInputDoFn(beam.DoFn):", streaming_source)

    def test_match_percentage_calculation_errors_are_tagged_not_logged_only(self):
        streaming_source = read_graph()
        percentage_path = REPO_ROOT / "dataflow/pipelines/streaming/transforms/match_percentage.py"
        self.assertTrue(percentage_path.exists(), "match percentage transform must exist")
        percentage_source = percentage_path.read_text()

        self.assertIn("class CalculateAdjustedTopMatchPercentageDoFn", percentage_source)
        self.assertIn("CalculateAdjustedTopMatchPercentageDoFn.OUTPUT_ERROR_TAG", percentage_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", percentage_source)
        self.assertIn("normalize_ai_score_to_unit", percentage_source)
        self.assertIn('"Invalid user_qas shape for match percentage calculation"', percentage_source)
        self.assertIn('"Invalid top match shape for match percentage calculation"', percentage_source)
        self.assertIn('"operation": "calculate_adjusted_top_match_percentage"', percentage_source)
        self.assertIn("CalculateAdjustedTopMatchPercentage", streaming_source)
        self.assertIn("match_percentage_results.error | \"DLQ_MatchPercentageErrors\" >> dlq_sink(\"MatchPercentageErrors\")", streaming_source)
        self.assertIn("matches_with_percentage = match_percentage_results.main", streaming_source)
        self.assertNotIn("def calculate_adjusted_top_match_percentage(element):", streaming_source)
        self.assertNotIn("Error calculating adjusted top score", streaming_source)

    def test_final_match_write_and_actions_are_authoritatively_eligibility_gated(self):
        streaming_source = read_graph()
        final_gate_path = REPO_ROOT / "dataflow/pipelines/streaming/transforms/final_eligibility.py"
        self.assertTrue(final_gate_path.exists(), "final eligibility gate module must exist")
        final_gate_source = final_gate_path.read_text()

        self.assertIn("ApplyFinalMatchEligibilityGate", streaming_source)
        self.assertLess(
            streaming_source.index('| "ApplyFinalMatchEligibilityGate"'),
            streaming_source.index('| "CalculateAdjustedTopMatchPercentage"'),
        )
        self.assertLess(
            streaming_source.index('| "ApplyFinalMatchEligibilityGate"'),
            streaming_source.index('| "WriteMatchesToFirestore"'),
        )
        self.assertLess(
            streaming_source.index('| "ApplyFinalMatchEligibilityGate"'),
            streaming_source.index('| "ScheduleDelayedMatching"'),
        )
        self.assertLess(
            streaming_source.index('| "ApplyFinalMatchEligibilityGate"'),
            streaming_source.index('| "HandleMatchActions"'),
        )
        self.assertIn("class FinalMatchEligibilityGateDoFn", final_gate_source)
        self.assertIn("eligible_pair(source, other)", final_gate_source)
        self.assertIn("participantVersions", final_gate_source)
        self.assertIn("candidateVersions", final_gate_source)
        self.assertIn("match.get('id')", final_gate_source)
        self.assertIn("filtered_matches", final_gate_source)

    def test_empty_final_matches_are_written_but_do_not_trigger_side_effects(self):
        streaming_source = read_graph()
        side_effect_path = REPO_ROOT / "dataflow/pipelines/streaming/transforms/match_side_effect_input.py"
        self.assertTrue(side_effect_path.exists(), "side-effect input filter transform must exist")
        side_effect_source = side_effect_path.read_text()

        self.assertIn("matches_with_percentage", streaming_source)
        self.assertIn("non_empty_matches_for_side_effects", streaming_source)
        self.assertIn("class FilterNonEmptyMatchesForSideEffectsDoFn", side_effect_source)
        self.assertIn("FilterNonEmptyMatchesForSideEffectsDoFn.OUTPUT_ERROR_TAG", side_effect_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", side_effect_source)
        self.assertIn('"operation": "filter_non_empty_matches_for_side_effects"', side_effect_source)
        self.assertIn('"Malformed match write output before side effects"', side_effect_source)
        self.assertIn("matches=matches", side_effect_source)
        self.assertIn("side_effect_filter_results.error | \"DLQ_MatchSideEffectInputErrors\" >> dlq_sink(\"MatchSideEffectInputErrors\")", streaming_source)
        self.assertIn("non_empty_matches_for_side_effects = side_effect_filter_results.main", streaming_source)
        self.assertNotIn("beam.Filter(lambda element: bool(element.get('matches')))", streaming_source)
        self.assertLess(
            streaming_source.index('| "CalculateAdjustedTopMatchPercentage"'),
            streaming_source.index('| "WriteMatchesToFirestore"'),
        )
        self.assertLess(
            streaming_source.index('| "CalculateAdjustedTopMatchPercentage"'),
            streaming_source.index('| "FilterNonEmptyMatchesForSideEffects"'),
        )
        self.assertLess(
            streaming_source.index('| "FilterNonEmptyMatchesForSideEffects"'),
            streaming_source.index('| "ScheduleDelayedMatching"'),
        )
        self.assertLess(
            streaming_source.index('| "FilterNonEmptyMatchesForSideEffects"'),
            streaming_source.index('| "HandleMatchActions"'),
        )
        schedule_block = streaming_source[
            streaming_source.index("schedule_results = ("):
            streaming_source.index("schedule_errors = schedule_results.error")
        ]
        action_block = streaming_source[
            streaming_source.index("action_results = ("):
            streaming_source.index("action_errors = action_results.error")
        ]
        self.assertIn("non_empty_matches_for_side_effects", schedule_block)
        self.assertIn("non_empty_matches_for_side_effects", action_block)
