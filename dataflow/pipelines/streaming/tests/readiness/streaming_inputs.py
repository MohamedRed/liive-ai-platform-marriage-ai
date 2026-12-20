from __future__ import annotations

import ast

from .support import REPO_ROOT, read


class StreamingInputsChecks:
    def test_streaming_uses_ptransform_wrappers_and_imports_update_lying_score(self):
        source = read("dataflow/pipelines/streaming/streaming.py")
        tree = ast.parse(source)
        imported_names = {
            alias.asname or alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        }

        self.assertIn("UpdateLyingScoreDoFn", imported_names)
        self.assertIn("ParseAnswerIntoStatements", imported_names)
        self.assertIn(">> ParseAnswerIntoStatements(", source)
        self.assertNotIn(">> ParseAnswerStatementsDoFn(", source)

    def test_streaming_graph_has_no_known_composite_transform_wiring_blockers(self):
        source = read("dataflow/pipelines/streaming/streaming.py")

        self.assertNotIn("RerankMatchesDoFn.OUTPUT_ERROR_TAG", source)
        self.assertNotIn("RerankAndScoreMatches(\n                project_id=known_args.project,\n                profiles_collection=user_info_collection, \n                pdf_bucket=known_args.pdf_bucket,\n                pdf_instructions_path=known_args.pdf_instructions_path\n            ).with_outputs", source)
        self.assertNotIn(".with_outputs(ProcessAndValidateProfile", source)
        self.assertNotIn("layer4_candidates_tagged[Layer4CandidateDoFn.OUTPUT_CANDIDATES_TAG]", source)
        self.assertNotIn(".with_outputs(WriteMatchesToFirestore", source)
        self.assertNotIn(".with_outputs(ScheduleDelayedMatching", source)
        self.assertNotIn(".with_outputs(HandleMatchActions", source)

    def test_lying_score_input_format_errors_are_tagged_not_lambda_failures(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        formatter_path = REPO_ROOT / "dataflow/pipelines/streaming/transforms/lying_score_input.py"
        self.assertTrue(formatter_path.exists(), "lying score input formatter transform must exist")
        formatter_source = formatter_path.read_text()

        self.assertIn("class FormatForLyingScoreDoFn", formatter_source)
        self.assertIn("FormatForLyingScoreDoFn.OUTPUT_ERROR_TAG", formatter_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", formatter_source)
        self.assertIn('"operation": "format_for_lying_score"', formatter_source)
        self.assertIn('"Missing fields for lying score input"', formatter_source)
        self.assertIn('"profile_id": user_id', formatter_source)
        self.assertIn('"qa_id": question_id', formatter_source)
        self.assertIn("FormatForLyingScore", streaming_source)
        self.assertIn("lying_score_input_results.error | \"DLQ_LyingScoreInputErrors\" >> dlq_sink(\"LyingScoreInputErrors\")", streaming_source)
        self.assertIn("lying_score_input = lying_score_input_results.main", streaming_source)
        self.assertNotIn("| \"FormatForLyingScore\" >> beam.Map(\n                lambda x:", streaming_source)

    def test_streaming_lying_score_errors_are_tagged_and_written_to_dlq(self):
        source = read("dataflow/pipelines/streaming/streaming.py")
        reranking_source = read("dataflow/pipelines/streaming/transforms/reranking.py")

        reranking_tree = ast.parse(reranking_source)
        class_error_tags = {
            node.name: any(
                isinstance(stmt, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == "OUTPUT_ERROR_TAG" for target in stmt.targets)
                for stmt in node.body
            )
            for node in reranking_tree.body
            if isinstance(node, ast.ClassDef)
        }

        self.assertTrue(class_error_tags.get("CalculateLyingScoreDoFn"))
        self.assertTrue(class_error_tags.get("UpdateLyingScoreDoFn"))
        self.assertIn("calculated_lying_scores_results =", source)
        self.assertIn(".with_outputs(CalculateLyingScoreDoFn.OUTPUT_ERROR_TAG, main='main')", source)
        self.assertIn("lying_score_errors | \"DLQ_LyingScoreErrors\" >> dlq_sink(\"LyingScoreErrors\")", source)
        self.assertIn("calculated_lying_scores = calculated_lying_scores_results.main", source)
        self.assertIn("update_lying_score_results =", source)
        self.assertIn(".with_outputs(UpdateLyingScoreDoFn.OUTPUT_ERROR_TAG, main='main')", source)
        self.assertIn("update_lying_score_errors | \"DLQ_UpdateLyingScoreErrors\" >> dlq_sink(\"UpdateLyingScoreErrors\")", source)
        self.assertNotIn("raise # Propagate error for DLQ", reranking_source)

    def test_streaming_pinecone_embedding_store_errors_are_tagged_and_written_to_dlq(self):
        source = read("dataflow/pipelines/streaming/streaming.py")
        pinecone_source = read("dataflow/pipelines/streaming/transforms/pinecone_ops.py")
        pinecone_tree = ast.parse(pinecone_source)
        class_error_tags = {
            node.name: any(
                isinstance(stmt, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == "OUTPUT_ERROR_TAG" for target in stmt.targets)
                for stmt in node.body
            )
            for node in pinecone_tree.body
            if isinstance(node, ast.ClassDef)
        }

        self.assertTrue(class_error_tags.get("StoreIndividualEmbeddingsDoFn"))
        self.assertIn("StoreIndividualEmbeddingsDoFn.OUTPUT_ERROR_TAG", pinecone_source)
        self.assertIn(").with_outputs(StoreIndividualEmbeddingsDoFn.OUTPUT_ERROR_TAG, main='main')", pinecone_source)
        self.assertIn("store_statement_embeddings_results =", source)
        self.assertIn("store_statement_embeddings_results.error | \"DLQ_StoreStatementEmbeddingsErrors\" >> dlq_sink(\"StoreStatementEmbeddingsErrors\")", source)
        self.assertNotIn("raise\n        finally:\n            self.batch = []", pinecone_source)

    def test_active_pinecone_setup_failures_are_tagged_not_raised(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        pinecone_source = read("dataflow/pipelines/streaming/transforms/pinecone_ops.py")

        for class_name in (
            "DeleteStaleQuestionVectorsDoFn",
            "StoreIndividualEmbeddingsDoFn",
            "QueryPinecone",
        ):
            self.assertIn(f"{class_name}.OUTPUT_ERROR_TAG", pinecone_source)

        self.assertIn("setup_error_message", pinecone_source)
        self.assertIn("DeleteStaleQuestionVectorsDoFn setup failed", pinecone_source)
        self.assertIn("StoreIndividualEmbeddingsDoFn setup failed", pinecone_source)
        self.assertIn("QueryPinecone setup failed", pinecone_source)
        self.assertIn('"error_message": self.setup_error_message or "DeleteStaleQuestionVectorsDoFn setup failed"', pinecone_source)
        self.assertIn('"error_message": self.setup_error_message or "StoreIndividualEmbeddingsDoFn setup failed"', pinecone_source)
        self.assertIn('"error_message": self.setup_error_message or "QueryPinecone setup failed"', pinecone_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", pinecone_source)
        self.assertIn(").with_outputs(DeleteStaleQuestionVectorsDoFn.OUTPUT_ERROR_TAG, main='main')", pinecone_source)
        self.assertIn(").with_outputs(StoreIndividualEmbeddingsDoFn.OUTPUT_ERROR_TAG, main='main')", pinecone_source)
        self.assertIn(").with_outputs(QueryPinecone.OUTPUT_ERROR_TAG, main='main')", pinecone_source)
        self.assertIn("stale_vector_cleanup_results.error | \"DLQ_StaleVectorCleanupErrors\" >> dlq_sink(\"StaleVectorCleanupErrors\")", streaming_source)
        self.assertIn("store_statement_embeddings_results.error | \"DLQ_StoreStatementEmbeddingsErrors\" >> dlq_sink(\"StoreStatementEmbeddingsErrors\")", streaming_source)
        self.assertIn("statement_match_hits_results.error | \"DLQ_StatementQueryErrors\" >> dlq_sink(\"StatementQueryErrors\")", streaming_source)
        self.assertNotIn("Failed to setup Pinecone cleanup client or connect to index: {e}", pinecone_source)
        self.assertNotIn("Failed to setup Pinecone client or connect to index: {e}", pinecone_source)
        self.assertNotIn("Failed to setup Pinecone client or connect to index '{self.pinecone_index_name}': {e}", pinecone_source)
        self.assertNotIn("Pinecone stale-vector cleanup setup failed", pinecone_source)
        self.assertNotIn("Pinecone embedding store setup failed", pinecone_source)
        self.assertNotIn("Pinecone query setup failed", pinecone_source)
        self.assertNotIn("Pinecone index not initialized in stale-vector cleanup", pinecone_source)
        self.assertNotIn("Pinecone index not initialized in embedding store", pinecone_source)
        self.assertNotIn("Pinecone index not initialized in process", pinecone_source)
        self.assertNotIn("Pinecone index not initialized. Skipping query.", pinecone_source)
        self.assertNotIn("raise\n\n    def process(self, element: Dict[str, Any]):", pinecone_source)
        self.assertNotIn("raise\n\n    def process(self, element: Tuple[str, List[float], Dict[str, Any]]):", pinecone_source)
        self.assertNotIn("raise\n\n    def process(self, item: Tuple[str, List[float], Dict[str, Any]]):", pinecone_source)

    def test_next_question_candidate_setup_failures_are_tagged_not_raised(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        next_question_source = read("dataflow/pipelines/streaming/transforms/next_question.py")

        for class_name in (
            "Layer1CandidateDoFn",
            "Layer2CandidateDoFn",
            "Layer3CandidateDoFn",
            "Layer4CandidateDoFn",
        ):
            self.assertIn(f"class {class_name}", next_question_source)

        self.assertGreaterEqual(next_question_source.count("OUTPUT_ERROR_TAG = 'errors'"), 4)
        self.assertIn("setup_error_message", next_question_source)
        self.assertIn("partial_setup_error_message", next_question_source)
        self.assertIn("Layer1CandidateDoFn setup failed", next_question_source)
        self.assertIn("Layer2CandidateDoFn setup failed", next_question_source)
        self.assertIn("Layer3CandidateDoFn setup failed", next_question_source)
        self.assertIn("Layer4CandidateDoFn setup failed", next_question_source)
        self.assertIn("error_message = self.setup_error_message or \"Layer1CandidateDoFn setup failed\"", next_question_source)
        self.assertIn("error_message = self.setup_error_message or \"Layer2CandidateDoFn setup failed\"", next_question_source)
        self.assertIn("error_message = self.setup_error_message or \"Layer3CandidateDoFn setup failed\"", next_question_source)
        self.assertIn("error_message = self.setup_error_message or \"Layer4CandidateDoFn setup failed\"", next_question_source)
        self.assertIn("if not self.db or not self.prediction_client or not self.model_endpoint", next_question_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", next_question_source)
        self.assertIn("if self.partial_setup_error_message:", next_question_source)
        self.assertIn("'error': self.partial_setup_error_message", next_question_source)
        self.assertIn("'partial_setup_failure': True", next_question_source)
        self.assertIn("clarification_candidates, layer1_error_message = self._call_llm_for_clarification", next_question_source)
        self.assertIn("'partial_candidate_generation_failure': True", next_question_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {'error': layer1_error_message", next_question_source)
        self.assertIn("layer3_candidates, layer3_error_message = self._call_llm_for_analysis_and_candidates", next_question_source)
        self.assertIn("'partial_candidate_generation_failure': True", next_question_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {'error': layer3_error_message", next_question_source)
        self.assertIn("layer1_errors | \"DLQ_Layer1Errors\" >> dlq_sink(\"Layer1Errors\")", streaming_source)
        self.assertIn("layer2_errors | \"DLQ_Layer2Errors\" >> dlq_sink(\"Layer2Errors\")", streaming_source)
        self.assertIn("layer3_errors | \"DLQ_Layer3Errors\" >> dlq_sink(\"Layer3Errors\")", streaming_source)
        self.assertIn("layer4_errors | \"DLQ_Layer4Errors\" >> dlq_sink(\"Layer4Errors\")", streaming_source)
        self.assertNotIn("Failed Layer1CandidateDoFn setup due to missing library: {e}", next_question_source)
        self.assertNotIn("Failed Layer1CandidateDoFn setup: {e}", next_question_source)
        self.assertNotIn("Failed Layer2CandidateDoFn setup: {e}", next_question_source)
        self.assertNotIn("Could not load Layer 2 question templates", next_question_source)
        self.assertNotIn("Layer 2 templates are empty or failed to load during setup", next_question_source)
        self.assertNotIn("Failed Layer3CandidateDoFn setup due to missing aiplatform v1beta1 library: {e}", next_question_source)
        self.assertNotIn("Failed Layer3CandidateDoFn setup: {e}", next_question_source)
        self.assertNotIn("if setup_errors and not any(loaded_summary.values())", next_question_source)
        self.assertNotIn("preserve failures for per-element DLQ if no usable templates load", next_question_source)
        self.assertNotIn("Vertex AI client not loaded", next_question_source)
        self.assertNotIn("# Propagate exception to potentially fail the pipeline startup", next_question_source)

    def test_layer2_candidate_keying_errors_are_tagged_not_inline_lambda_failures(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        layer_input_path = REPO_ROOT / "dataflow/pipelines/streaming/transforms/next_question_input.py"
        self.assertTrue(layer_input_path.exists(), "next-question input formatting transform must exist")
        layer_input_source = layer_input_path.read_text()

        self.assertIn("class KeyLayer2CandidatesDoFn", layer_input_source)
        self.assertIn("KeyLayer2CandidatesDoFn.OUTPUT_ERROR_TAG", layer_input_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", layer_input_source)
        self.assertIn('"operation": "key_layer2_candidates"', layer_input_source)
        self.assertIn('"Malformed Layer 2 candidate output"', layer_input_source)
        self.assertIn('"user_id": user_id', layer_input_source)
        self.assertIn("candidates=candidates", layer_input_source)
        self.assertIn("KeyLayer2Candidates", streaming_source)
        self.assertIn("layer2_keying_results.error | \"DLQ_Layer2KeyingErrors\" >> dlq_sink(\"Layer2KeyingErrors\")", streaming_source)
        self.assertIn("layer2_candidates_tagged = layer2_keying_results.main", streaming_source)
        self.assertNotIn("| \"KeyLayer2Candidates\" >> beam.Map(lambda x: (x['user_id'], x.get('candidates', [])))", streaming_source)

    def test_layer3_input_format_errors_are_tagged_not_inline_lambda_failures(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        layer_input_path = REPO_ROOT / "dataflow/pipelines/streaming/transforms/next_question_input.py"
        self.assertTrue(layer_input_path.exists(), "next-question input formatting transform must exist")
        layer_input_source = layer_input_path.read_text()

        self.assertIn("class FormatInputForLayer3DoFn", layer_input_source)
        self.assertIn("FormatInputForLayer3DoFn.OUTPUT_ERROR_TAG", layer_input_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", layer_input_source)
        self.assertIn('"operation": "format_input_for_layer3"', layer_input_source)
        self.assertIn('"Malformed Layer 3 input"', layer_input_source)
        self.assertIn('"user_id": user_id', layer_input_source)
        self.assertIn('"matches": matches', layer_input_source)
        self.assertIn("FormatInputForLayer3", streaming_source)
        self.assertIn("layer3_input_results.error | \"DLQ_Layer3InputErrors\" >> dlq_sink(\"Layer3InputErrors\")", streaming_source)
        self.assertIn("layer3_input = layer3_input_results.main", streaming_source)
        self.assertNotIn("| \"FormatInputForLayer3\" >> beam.Map(lambda x: {'user_id': x[0], 'matches': x[1]})", streaming_source)

    def test_select_best_question_setup_failures_are_tagged_not_silent_fallbacks(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        next_question_source = read("dataflow/pipelines/streaming/transforms/next_question.py")

        self.assertIn("class SelectBestQuestionDoFn", next_question_source)
        self.assertIn("SelectBestQuestionDoFn.OUTPUT_ERROR_TAG", streaming_source)
        self.assertIn("setup_error_message", next_question_source)
        self.assertIn("SelectBestQuestionDoFn setup failed", next_question_source)
        self.assertIn("error_message = self.setup_error_message or \"SelectBestQuestionDoFn setup failed\"", next_question_source)
        self.assertIn("error_message = self.setup_error_message or \"SelectBestQuestionDoFn selector LLM failed\"", next_question_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", next_question_source)
        # The first pass never persisted its selection; only the final pass is needed.
        self.assertNotIn("SelectBestNextQuestionFirstPass", streaming_source)
        self.assertIn("selection_errors_final | \"DLQ_SelectionErrorsFinalPass\" >> dlq_sink(\"SelectionErrorsFinalPass\")", streaming_source)
        self.assertNotIn("SelectBestQuestionDoFn: Failed to initialize Prediction client in setup: {e}", next_question_source)
        self.assertNotIn("Selector LLM client not initialized", next_question_source)
        self.assertNotIn("Selector LLM failed. Falling back to highest priority", next_question_source)
        self.assertNotIn("pass # Ensure it yields fallback", next_question_source)

    def test_update_next_question_setup_failures_are_tagged_not_raised(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        next_question_source = read("dataflow/pipelines/streaming/transforms/next_question.py")

        self.assertIn("class UpdateNextQuestionDoFn", next_question_source)
        self.assertIn("OUTPUT_ERROR_TAG = 'errors'", next_question_source)
        self.assertIn("setup_error_message", next_question_source)
        self.assertIn("UpdateNextQuestionDoFn setup failed", next_question_source)
        self.assertIn("error_message = self.setup_error_message or \"UpdateNextQuestionDoFn setup failed\"", next_question_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", next_question_source)
        self.assertIn("Clearing next-question suggestion failed", next_question_source)
        self.assertIn("'operation': 'clear_next_question_suggestion'", next_question_source)
        self.assertIn(").with_outputs(UpdateNextQuestionDoFn.OUTPUT_ERROR_TAG, main='main')", streaming_source)
        self.assertIn("update_next_q_errors | \"DLQ_UpdateNextQErrors\" >> dlq_sink(\"UpdateNextQErrors\")", streaming_source)
        self.assertNotIn("Failed UpdateNextQuestionDoFn setup: {e}", next_question_source)
        self.assertNotIn("# ... (error handling for db init) ...", next_question_source)
