from __future__ import annotations

import ast
import importlib
import types

from .support import read


class WriteGuardsChecks:
    def test_final_match_write_guard_is_idempotent_and_freshness_aware(self):
        guard = importlib.import_module("dataflow.pipelines.streaming.transforms.match_write_guard")
        base_element = {
            "user_id": "user-a",
            "matches": [
                {
                    "id": "match-a",
                    "ai_score": 92,
                    "scoreboard_score": 0.83,
                    "sourceScoreboardUpdatedAt": "2026-06-20T11:00:00Z",
                }
            ],
            "topMatchPercentage": 88,
            "rawTopMatchAiScore": 0.92,
        }
        reordered_element = {
            "rawTopMatchAiScore": 0.92,
            "matches": [dict(reversed(list(base_element["matches"][0].items())))],
            "topMatchPercentage": 88,
            "user_id": "user-a",
        }

        fingerprint = guard.build_match_write_fingerprint(base_element)

        self.assertEqual(fingerprint, guard.build_match_write_fingerprint(reordered_element))
        self.assertEqual(
            guard.extract_match_write_source_version(base_element),
            "2026-06-20T11:00:00Z",
        )
        self.assertTrue(guard.should_apply_match_write({}, "2026-06-20T11:00:00Z", fingerprint))
        self.assertFalse(guard.should_apply_match_write(
            {
                "matchWriteFingerprint": fingerprint,
                "matchWriteSourceVersion": "2026-06-20T11:00:00Z",
            },
            "2026-06-20T11:00:00Z",
            fingerprint,
        ))
        self.assertFalse(guard.should_apply_match_write(
            {"matchWriteSourceVersion": "2026-06-20T12:00:00Z"},
            "2026-06-20T11:00:00Z",
            "older-different-fingerprint",
        ))
        self.assertTrue(guard.should_apply_match_write(
            {"matchWriteSourceVersion": "2026-06-20T10:00:00Z"},
            "2026-06-20T11:00:00Z",
            "newer-different-fingerprint",
        ))

    def test_final_match_writer_audits_guarded_writes_and_side_effects_follow_successful_writes(self):
        firestore_source = read("dataflow/pipelines/streaming/transforms/firestore_io.py")
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")

        self.assertIn("build_match_write_fingerprint", firestore_source)
        self.assertIn("extract_match_write_source_version", firestore_source)
        self.assertIn("should_apply_match_write", firestore_source)
        refresh_source = read("dataflow/pipelines/streaming/transforms/refresh_write.py")
        self.assertIn("commit_refresh_document", firestore_source)
        self.assertIn("doc_ref.get(transaction=transaction)", refresh_source)
        self.assertIn("transaction.set(doc_ref, update, merge=True)", refresh_source)
        self.assertIn("matchWriteFingerprint", firestore_source)
        self.assertIn("matchWriteSourceVersion", firestore_source)
        self.assertIn("lastMatchWriteAt", firestore_source)
        self.assertIn("stale_or_duplicate_match_writes_skipped", firestore_source)

        self.assertIn("successful_match_writes = write_match_results.main", streaming_source)
        self.assertIn("non_empty_matches_for_side_effects", streaming_source)
        side_effect_filter_block = streaming_source[
            streaming_source.index("side_effect_filter_results = ("):
            streaming_source.index("# Schedule Delayed Matching")
        ]
        self.assertIn("successful_match_writes", side_effect_filter_block)
        self.assertNotIn("matches_with_percentage", side_effect_filter_block)


    def test_debug_stages_are_wrapped_in_par_do(self):
        tree = ast.parse(read("dataflow/pipelines/streaming/streaming.py"))
        direct_calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.BinOp)
            and isinstance(node.op, ast.RShift)
            and isinstance(node.right, ast.Call)
            and isinstance(node.right.func, ast.Name)
            and node.right.func.id == "DebugLogDoFn"
        ]
        self.assertEqual(direct_calls, [])
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "DebugLogDoFn"
        ]
        self.assertTrue(calls)
        self.assertTrue(all(len(call.args) == 1 and not call.keywords for call in calls))

    def test_debug_stage_passes_through_without_logging_interview_payload(self):
        import logging

        tree = ast.parse(read("dataflow/pipelines/streaming/transforms/common.py"))
        debug_class = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "DebugLogDoFn"
        )
        namespace = {
            "beam": types.SimpleNamespace(DoFn=object),
            "logging": logging,
            "__name__": "test_private_debug_stage",
        }
        exec(compile(ast.Module(body=[debug_class], type_ignores=[]), "<debug-stage>", "exec"), namespace)
        payload = {"answer": "synthetic confidential marriage answer"}
        stage = namespace["DebugLogDoFn"]("TestStage")
        with self.assertLogs("test_private_debug_stage", level="DEBUG") as captured:
            output = list(stage.process(payload))
        self.assertIs(output[0], payload)
        self.assertIn("TestStage", " ".join(captured.output))
        self.assertNotIn(payload["answer"], " ".join(captured.output))

    def test_dlq_factory_returns_par_do_without_string_shift(self):
        tree = ast.parse(read("dataflow/pipelines/streaming/streaming.py"))
        factory = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "dlq_sink"
        )
        namespace = {
            "beam": types.SimpleNamespace(ParDo=lambda sink: ("ParDo", sink)),
            "WriteToDLQFn": lambda path: ("DLQ", path),
            "known_args": types.SimpleNamespace(dlq_gcs_path="gs://synthetic-test/dlq"),
        }
        exec(compile(ast.Module(body=[factory], type_ignores=[]), "<dlq-factory>", "exec"), namespace)
        self.assertEqual(
            namespace["dlq_sink"]("SyntheticErrors"),
            ("ParDo", ("DLQ", "gs://synthetic-test/dlq")),
        )

    def test_final_selection_joins_keyed_reranking_results_only(self):
        source = read("dataflow/pipelines/streaming/streaming.py")
        tree = ast.parse(source)
        keying_assignment = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "keyed_reranking_results" for t in node.targets)
        )
        keyer = next(node for node in ast.walk(keying_assignment) if isinstance(node, ast.Lambda))
        key = eval(compile(ast.Expression(body=keyer), "<key-reranking>", "eval"))
        payload = {"user_id": "synthetic-user", "matches": []}
        self.assertEqual(key(payload), ("synthetic-user", payload))
        self.assertIn("RERANKING_RESULTS_TAG: keyed_reranking_results", source)
        self.assertNotIn("RERANKING_RESULTS_TAG: matches_with_percentage", source)

    def test_candidate_tags_are_explicit_side_outputs(self):
        source = read("dataflow/pipelines/streaming/streaming.py")
        for layer in (3, 4):
            with self.subTest(layer=layer):
                name = f"Layer{layer}CandidateDoFn"
                self.assertIn(
                    f".with_outputs({name}.OUTPUT_CANDIDATES_TAG, {name}.OUTPUT_ERROR_TAG)",
                    source,
                )
                self.assertNotIn(f"main={name}.OUTPUT_CANDIDATES_TAG", source)
