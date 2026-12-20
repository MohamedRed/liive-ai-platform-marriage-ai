from __future__ import annotations

import importlib
import json
import sys
import tempfile
import types
from pathlib import Path

from .support import read


class ProfileHistoryChecks:
    def test_trigger_event_parser_dlq_error_paths_do_not_assume_pubsub_data(self):
        common_source = read("dataflow/pipelines/streaming/transforms/common.py")
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")

        self.assertIn("class ParseFirestoreTriggerEventDoFn", common_source)
        self.assertIn("def _raw_data_for_dlq", common_source)
        self.assertIn("raw_data = self._raw_data_for_dlq(element)", common_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", common_source)
        self.assertIn("parsing_errors | \"DLQ_ParsingErrors\" >> dlq_sink(\"ParsingErrors\")", streaming_source)
        self.assertNotIn("element.data[:200]", common_source)
        self.assertNotIn("repr(element.data)", common_source)

    def test_fetch_user_history_setup_failures_are_tagged_not_generic(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        common_source = read("dataflow/pipelines/streaming/transforms/common.py")

        self.assertIn("FetchUserHistoryDoFn.ERROR_TAG", streaming_source)
        self.assertIn("setup_error_message", common_source)
        self.assertIn("FetchUserHistoryDoFn setup failed", common_source)
        self.assertIn("error_message = self.setup_error_message or \"FetchUserHistoryDoFn setup failed\"", common_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.ERROR_TAG", common_source)
        self.assertIn(").with_outputs(FetchUserHistoryDoFn.ERROR_TAG, main='main')", streaming_source)
        self.assertIn("user_history_results[FetchUserHistoryDoFn.ERROR_TAG] | \"DLQ_UserHistoryErrors\" >> dlq_sink(\"UserHistoryErrors\")", streaming_source)
        self.assertNotIn("Failed to initialize Firestore client in setup: {str(e)}", common_source)
        self.assertNotIn('"error_message": "Firestore client not initialized"', common_source)
        self.assertNotIn("# raise # Uncomment to fail fast", common_source)

    def test_fetch_full_qas_setup_failures_are_tagged_not_raised(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        common_source = read("dataflow/pipelines/streaming/transforms/common.py")

        self.assertIn("FetchFullQAsDoFn.OUTPUT_ERROR_TAG", common_source)
        self.assertIn("setup_error_message", common_source)
        self.assertIn("FetchFullQAsDoFn setup failed", common_source)
        self.assertIn("error_message = self.setup_error_message or \"FetchFullQAsDoFn setup failed\"", common_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", common_source)
        self.assertIn(").with_outputs(FetchFullQAsDoFn.OUTPUT_ERROR_TAG, main='main')", common_source)
        self.assertIn("fetch_qas_errors | \"DLQ_FetchQAsErrors\" >> dlq_sink(\"FetchQAsErrors\")", streaming_source)
        self.assertNotIn("FetchFullQAsDoFn: Failed to initialize Firestore client in setup: {str(e)}", common_source)
        self.assertNotIn("Firestore client not initialized", common_source)
        self.assertNotIn("raise\n\n    def process(self, element: Tuple[str, Dict[str, Any]]):", common_source)

    def test_fetch_full_qas_input_keying_errors_are_tagged_not_inline_lambda_failures(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        common_source = read("dataflow/pipelines/streaming/transforms/common.py")

        self.assertIn("class KeyProfileForQAFetchDoFn", common_source)
        self.assertIn("OUTPUT_ERROR_TAG = 'error'", common_source)
        self.assertIn("Missing user_id for Q&A fetch keying", common_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", common_source)
        self.assertIn("beam.ParDo(KeyProfileForQAFetchDoFn()).with_outputs(", common_source)
        self.assertIn("KeyProfileForQAFetchDoFn.OUTPUT_ERROR_TAG, main='main'", common_source)
        self.assertIn("FlattenFetchFullQAsErrors", common_source)
        self.assertIn("return FetchFullQAsResult(main=fetch_results['main'], error=combined_errors)", common_source)
        self.assertIn("fetch_qas_errors | \"DLQ_FetchQAsErrors\" >> dlq_sink(\"FetchQAsErrors\")", streaming_source)
        self.assertNotIn("| 'KeyByUserForQAFetch' >> beam.Map(lambda x: (x['user_id'], x))", common_source)

    def test_profile_summary_setup_failures_are_tagged_not_raised(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        summary_source = read("dataflow/pipelines/streaming/transforms/profile_summarization.py")

        self.assertIn("GenerateProfileSummaryDoFn.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn("UpdateProfileSummaryInDedicatedCollectionDoFn.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn("setup_error_message", summary_source)
        self.assertIn("GenerateProfileSummaryDoFn setup failed", summary_source)
        self.assertIn("UpdateProfileSummaryInDedicatedCollectionDoFn setup failed", summary_source)
        self.assertIn("error_message = self.setup_error_message or \"GenerateProfileSummaryDoFn setup failed\"", summary_source)
        self.assertIn("error_message = self.setup_error_message or \"UpdateProfileSummaryInDedicatedCollectionDoFn setup failed\"", summary_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn(").with_outputs(GenerateProfileSummaryDoFn.OUTPUT_ERROR_TAG, main='main')", summary_source)
        self.assertIn(").with_outputs(UpdateProfileSummaryInDedicatedCollectionDoFn.OUTPUT_ERROR_TAG, main='main')", summary_source)
        self.assertIn("summary_results_tuple.generation_errors | \"DLQ_SummaryGenerationErrors\" >> dlq_sink(\"SummaryGenerationErrors\")", streaming_source)
        self.assertIn("summary_results_tuple.storage_errors | \"DLQ_SummaryStorageErrors\" >> dlq_sink(\"SummaryStorageErrors\")", streaming_source)
        self.assertNotIn("Failed GenerateProfileSummaryDoFn setup: {e}", summary_source)
        self.assertNotIn("Failed UpdateProfileSummaryInDedicatedCollectionDoFn setup: {e}", summary_source)
        self.assertNotIn("GenerateProfileSummaryDoFn not initialized", summary_source)
        self.assertNotIn("UpdateProfileSummaryInDedicatedCollectionDoFn not initialized", summary_source)
        self.assertNotIn("raise # Critical setup failure", summary_source)

    def test_profile_summary_empty_llm_output_is_tagged_not_silently_dropped(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        summary_source = read("dataflow/pipelines/streaming/transforms/profile_summarization.py")

        self.assertIn("GenerateProfileSummaryDoFn.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn("summary_text = response.choices[0].message.content.strip()", summary_source)
        self.assertIn('"error_message": "GenerateProfileSummaryDoFn empty summary generated"', summary_source)
        self.assertIn('"user_id": user_id', summary_source)
        self.assertIn('"element": element', summary_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn("summary_results_tuple.generation_errors | \"DLQ_SummaryGenerationErrors\" >> dlq_sink(\"SummaryGenerationErrors\")", streaming_source)
        self.assertNotIn("# Decide if we should yield to error or just log and not yield", summary_source)

    def test_profile_summary_missing_or_unformattable_qas_are_tagged_not_silently_dropped(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        summary_source = read("dataflow/pipelines/streaming/transforms/profile_summarization.py")

        self.assertIn("GenerateProfileSummaryDoFn.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn('"error_message": "GenerateProfileSummaryDoFn missing questions_answers"', summary_source)
        self.assertIn('"error_message": "GenerateProfileSummaryDoFn empty formatted Q&A text"', summary_source)
        self.assertIn('"user_id": user_id', summary_source)
        self.assertIn('"element": element', summary_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn("summary_results_tuple.generation_errors | \"DLQ_SummaryGenerationErrors\" >> dlq_sink(\"SummaryGenerationErrors\")", streaming_source)
        self.assertNotIn("# For now, just return and don't yield to main output. Consider error tag if this is unexpected.", summary_source)

    def test_profile_summary_qas_formatting_exceptions_are_tagged_not_bundle_failures(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        summary_source = read("dataflow/pipelines/streaming/transforms/profile_summarization.py")

        self.assertIn("GenerateProfileSummaryDoFn.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn("qas_text_for_prompt = self._prepare_qas_for_prompt(questions_answers)", summary_source)
        self.assertIn('"error_message": f"GenerateProfileSummaryDoFn Q&A formatting failed: {str(e)}"', summary_source)
        self.assertIn('"user_id": user_id', summary_source)
        self.assertIn('"element": element', summary_source)
        self.assertIn('"traceback": traceback.format_exc()', summary_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn("summary_results_tuple.generation_errors | \"DLQ_SummaryGenerationErrors\" >> dlq_sink(\"SummaryGenerationErrors\")", streaming_source)
        self.assertNotIn(
            "qas_text_for_prompt = self._prepare_qas_for_prompt(questions_answers)\n        if not qas_text_for_prompt.strip()",
            summary_source,
        )

    def test_profile_summary_qas_hash_failures_are_tagged_not_silent_empty_versions(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        summary_source = read("dataflow/pipelines/streaming/transforms/profile_summarization.py")

        self.assertIn("GenerateProfileSummaryDoFn.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn("qas_version_hash = generate_qas_hash(questions_answers)", summary_source)
        self.assertIn('"error_message": f"GenerateProfileSummaryDoFn Q&A hash generation failed: {str(e)}"', summary_source)
        self.assertIn('"user_id": user_id', summary_source)
        self.assertIn('"element": element', summary_source)
        self.assertIn('"traceback": traceback.format_exc()', summary_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG", summary_source)
        self.assertIn("summary_results_tuple.generation_errors | \"DLQ_SummaryGenerationErrors\" >> dlq_sink(\"SummaryGenerationErrors\")", streaming_source)
        self.assertNotIn('return "" # Fallback to empty string if hashing fails', summary_source)

    def test_streaming_dlq_writer_persists_structured_error_record(self):
        class _FakeMetrics:
            @staticmethod
            def counter(*_args, **_kwargs):
                return types.SimpleNamespace(inc=lambda *_args, **_kwargs: None)

        class _FakeFileSystems:
            @staticmethod
            def join(*parts):
                return str(Path(parts[0]).joinpath(*parts[1:]))

            @staticmethod
            def create(path):
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                return open(path, "wb")

        class _FakePCollection:
            def __class_getitem__(cls, _item):
                return cls

        fake_beam = types.ModuleType("apache_beam")
        fake_beam.DoFn = object
        fake_beam.Row = type("Row", (), {})
        fake_beam.PCollection = _FakePCollection
        fake_beam.PCollectionTuple = _FakePCollection
        fake_beam.ptransform_fn = lambda fn: fn
        fake_beam.pvalue = types.SimpleNamespace(TaggedOutput=lambda tag, value: (tag, value))
        fake_metrics = types.ModuleType("apache_beam.metrics")
        fake_metrics.Metrics = _FakeMetrics
        fake_filesystems = types.ModuleType("apache_beam.io.filesystems")
        fake_filesystems.FileSystems = _FakeFileSystems
        fake_io = types.ModuleType("apache_beam.io")
        fake_io.filesystems = fake_filesystems
        setattr(fake_io, "ReadFromPubSub", types.SimpleNamespace(PubsubMessage=type("PubsubMessage", (), {})))
        fake_beam.io = fake_io
        fake_google = types.ModuleType("google")
        fake_google_cloud = types.ModuleType("google.cloud")
        fake_google_protobuf = types.ModuleType("google.protobuf")
        fake_timestamp_pb2 = types.ModuleType("google.protobuf.timestamp_pb2")
        fake_firestore = types.ModuleType("google.cloud.firestore")
        setattr(fake_firestore, "Client", object)
        setattr(fake_google_cloud, "firestore", fake_firestore)
        setattr(fake_timestamp_pb2, "Timestamp", type("Timestamp", (), {}))

        stubbed_modules = {
            "apache_beam": fake_beam,
            "apache_beam.metrics": fake_metrics,
            "apache_beam.io": fake_io,
            "apache_beam.io.filesystems": fake_filesystems,
            "google": fake_google,
            "google.cloud": fake_google_cloud,
            "google.cloud.firestore": fake_firestore,
            "google.protobuf": fake_google_protobuf,
            "google.protobuf.timestamp_pb2": fake_timestamp_pb2,
        }
        original_modules = {name: sys.modules.get(name) for name in stubbed_modules}
        sys.modules.update(stubbed_modules)
        sys.modules.pop("dataflow.pipelines.streaming.transforms.common", None)
        try:
            common = importlib.import_module("dataflow.pipelines.streaming.transforms.common")
            with tempfile.TemporaryDirectory() as temp_dir:
                dlq_writer = common.WriteToDLQFn(temp_dir)
                maybe_output = dlq_writer.process(({"user_id": "user-1", "payload": b"bad"}, RuntimeError("boom")))
                if maybe_output is not None:
                    list(maybe_output)

                dlq_files = sorted(Path(temp_dir).glob("dlq-*.json"))
                self.assertEqual(len(dlq_files), 1)
                record = json.loads(dlq_files[0].read_text())
        finally:
            sys.modules.pop("dataflow.pipelines.streaming.transforms.common", None)
            for name, original in original_modules.items():
                if original is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = original

        self.assertEqual(record["failed_element"]["user_id"], "user-1")
        self.assertEqual(record["failed_element"]["payload"], "bad")
        self.assertIn("RuntimeError: boom", record["error_message"])
        self.assertIn("timestamp_utc", record)
        self.assertIn("error_traceback", record)
