from __future__ import annotations


from .support import REPO_ROOT, read


class AnswerExtractionChecks:
    def test_llm_rerank_input_format_errors_are_tagged_not_silently_dropped(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        formatter_path = REPO_ROOT / "dataflow/pipelines/streaming/transforms/llm_rerank_input.py"
        self.assertTrue(formatter_path.exists(), "LLM rerank input formatter transform must exist")
        formatter_source = formatter_path.read_text()

        self.assertIn("class FormatForLLMRerankDoFn", formatter_source)
        self.assertIn("FormatForLLMRerankDoFn.OUTPUT_ERROR_TAG", formatter_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", formatter_source)
        self.assertIn('"error_message": "Missing cross-encoded candidates for LLM rerank"', formatter_source)
        self.assertIn('"operation": "format_for_llm_rerank"', formatter_source)
        self.assertIn('"triggering_user_id": triggering_user_id', formatter_source)
        self.assertIn('"grouped_data": grouped_data', formatter_source)
        self.assertIn("PrepareForLLMRerank", formatter_source)
        self.assertIn("prepared_for_llm_rerank_results.error | \"DLQ_FormatForLLMRerankErrors\" >> dlq_sink(\"FormatForLLMRerankErrors\")", streaming_source)
        self.assertIn("prepared_for_llm_rerank = prepared_for_llm_rerank_results.main", streaming_source)
        self.assertNotIn("class FormatForLLMRerankDoFn(beam.DoFn):", streaming_source)
        self.assertNotIn("Skipping LLM rerank", streaming_source)

    def test_answer_parsing_setup_and_llm_failures_are_tagged_not_silently_main(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        answer_parsing_source = read("dataflow/pipelines/streaming/transforms/answer_parsing.py")

        self.assertIn("ParseAnswerStatementsDoFn.OUTPUT_ERROR_TAG", answer_parsing_source)
        self.assertIn("setup_error_message", answer_parsing_source)
        self.assertIn("ParseAnswerStatementsDoFn setup failed", answer_parsing_source)
        self.assertIn("error_message = self.setup_error_message or \"ParseAnswerStatementsDoFn setup failed\"", answer_parsing_source)
        self.assertIn("if not self.client:\n            error_message = self.setup_error_message or \"ParseAnswerStatementsDoFn setup failed\"\n            raise RuntimeError(error_message)", answer_parsing_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", answer_parsing_source)
        self.assertIn("raise RuntimeError(f\"LLM call failed for answer parsing", answer_parsing_source)
        self.assertIn("parse_error_message", answer_parsing_source)
        self.assertIn("statements, parse_error_message = self._parse_llm_response_for_statements", answer_parsing_source)
        self.assertIn("if parse_error_message:\n                    raise RuntimeError(parse_error_message)", answer_parsing_source)
        self.assertIn("ParseAnswerStatementsDoFn response parse failed", answer_parsing_source)
        self.assertIn("parsed_statements_results.error | \"DLQ_ParseStatementsErrors\" >> dlq_sink(\"ParseStatementsErrors\")", streaming_source)
        self.assertNotIn("Failed to setup OpenAI client for answer parsing: {e}", answer_parsing_source)
        self.assertNotIn("Answer parsing OpenAI client setup failed", answer_parsing_source)
        self.assertNotIn("OpenAI client not initialized for answer parsing", answer_parsing_source)
        self.assertNotIn("OpenAI client for answer parsing is not initialized", answer_parsing_source)
        self.assertNotIn("return []\n        except Exception as e:\n            self.logger.error(f\"LLM call failed for answer parsing", answer_parsing_source)

    def test_answer_parsing_invalid_input_shape_is_tagged_before_field_access(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        answer_parsing_source = read("dataflow/pipelines/streaming/transforms/answer_parsing.py")

        self.assertIn("ParseAnswerStatementsDoFn.OUTPUT_ERROR_TAG", answer_parsing_source)
        self.assertIn("if not isinstance(element, dict):", answer_parsing_source)
        self.assertIn('"error_message": "Invalid answer parsing input shape"', answer_parsing_source)
        self.assertIn('"element": element', answer_parsing_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", answer_parsing_source)
        self.assertIn("parsed_statements_results.error | \"DLQ_ParseStatementsErrors\" >> dlq_sink(\"ParseStatementsErrors\")", streaming_source)
        self.assertLess(
            answer_parsing_source.index("if not isinstance(element, dict):"),
            answer_parsing_source.index("user_id = element.get('user_id')"),
        )

    def test_statement_embedding_errors_are_tagged_and_written_to_dlq(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        embedding_source = read("dataflow/pipelines/streaming/transforms/embedding.py")

        self.assertIn("GenerateStatementEmbeddingsDoFn.OUTPUT_ERROR_TAG", embedding_source)
        self.assertIn("setup_error_message", embedding_source)
        self.assertIn("GenerateStatementEmbeddingsDoFn setup failed", embedding_source)
        self.assertIn("error_message = self.setup_error_message or \"GenerateStatementEmbeddingsDoFn setup failed\"", embedding_source)
        self.assertIn("raise RuntimeError(error_message)", embedding_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", embedding_source)
        self.assertIn("parsed_statements = element.get('parsed_statements')", embedding_source)
        self.assertIn("if parsed_statements is None:", embedding_source)
        self.assertIn('"error_message": "Missing parsed_statements for statement embedding"', embedding_source)
        self.assertIn("if not isinstance(parsed_statements, list):", embedding_source)
        self.assertIn('"error_message": "Invalid parsed_statements shape for statement embedding"', embedding_source)
        self.assertNotIn("parsed_statements = element.get('parsed_statements', [])", embedding_source)
        self.assertIn(".with_outputs(GenerateStatementEmbeddingsDoFn.OUTPUT_ERROR_TAG, main='main')", embedding_source)
        self.assertIn("return SimpleNamespace(main=embedding_results.main, error=embedding_results[GenerateStatementEmbeddingsDoFn.OUTPUT_ERROR_TAG])", embedding_source)
        self.assertIn("statement_embedding_results =", streaming_source)
        self.assertIn("statement_embedding_results.error | \"DLQ_StatementEmbeddingErrors\" >> dlq_sink(\"StatementEmbeddingErrors\")", streaming_source)
        self.assertIn("statement_embeddings = statement_embedding_results.main", streaming_source)
        self.assertNotIn("statement_embeddings = (\n            stale_vector_cleanup_results.main", streaming_source)
        self.assertNotIn("Failed to setup OpenAI client for statement embedding: {e}", embedding_source)
        self.assertNotIn("Statement embedding OpenAI client setup failed", embedding_source)
        self.assertNotIn("OpenAI client not initialized for statement embedding", embedding_source)
        self.assertNotIn("OpenAI client for embedding is not initialized", embedding_source)

    def test_statement_embedding_rejects_invalid_facets_before_embedding(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        embedding_source = read("dataflow/pipelines/streaming/transforms/embedding.py")

        self.assertIn("GenerateStatementEmbeddingsDoFn.OUTPUT_ERROR_TAG", embedding_source)
        self.assertIn("if facet not in ('attribute', 'preference'):", embedding_source)
        self.assertIn('"error_message": "Invalid statement facet for embedding"', embedding_source)
        self.assertIn('"statement": statement_data', embedding_source)
        self.assertIn('"statement_index": stmt_index', embedding_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", embedding_source)
        self.assertIn("statement_embedding_results.error | \"DLQ_StatementEmbeddingErrors\" >> dlq_sink(\"StatementEmbeddingErrors\")", streaming_source)
        self.assertLess(
            embedding_source.index("if facet not in ('attribute', 'preference'):"),
            embedding_source.index("embedding_vector = self._get_embedding(text_to_embed)"),
        )
