"""Credential-free regression tests for the active streaming backend.

Unlike dependency-only smoke checks, these tests import the application module,
exercise real candidate selection, and run a bounded Beam grouping pipeline.
They never initialize cloud clients or invoke an external model.
"""

from __future__ import annotations

import importlib
import logging
import unittest
from unittest.mock import patch

from dataflow.pipelines.streaming.utils.llm_helpers import (
    construct_vertex_prompt,
    parse_llm_json_output,
)
from dataflow.pipelines.streaming.utils.question_helpers import (
    answered_question_ids,
    grouped_candidates,
    grouped_history,
    top_match_question,
)


def synthetic_reranking():
    return {
        "user_id": "synthetic-user",
        "matches": [{
            "id": "synthetic-partner",
            "ai_score": 80,
            "suggested_questions": [
                {"question": "", "rationale": "ignore invalid question"},
                {
                    "question": "How would you discuss household expenses?",
                    "rationale": "Private fictional candidate detail",
                    "section": "finances",
                },
            ],
        }],
    }


class QuestionHelperTests(unittest.TestCase):
    def test_json_response_parser_distinguishes_invalid_from_empty(self):
        logger = logging.getLogger("synthetic-question-test")
        self.assertEqual(parse_llm_json_output("[]", logger), [])
        self.assertEqual(
            parse_llm_json_output('```json\n["A question?"]\n```', logger),
            ["A question?"],
        )
        with self.assertLogs(logger, level="WARNING") as captured:
            self.assertIsNone(parse_llm_json_output("private malformed text", logger))
        self.assertNotIn("private malformed text", " ".join(captured.output))

    def test_legacy_prompt_shape(self):
        prompt = construct_vertex_prompt("instruction", "fictional input")
        self.assertEqual(
            [entry["role"] for entry in prompt["contents"]],
            ["user", "model", "user"],
        )
        self.assertEqual(prompt["contents"][-1]["parts"][0]["text"], "fictional input")

    def test_grouped_candidates_are_not_discarded(self):
        first = {"text": "First question?", "layer": 2}
        second = {"question_text": "Second question?", "layer": 3}
        self.assertEqual(
            grouped_candidates([[first], [], [second, {"text": ""}, None]]),
            [first, second],
        )

    def test_history_map_preserves_ids_without_mutating_source(self):
        history = {"assessment-1": {"answer": "fictional answer"}}
        self.assertEqual(
            grouped_history([history]),
            [{"id": "assessment-1", "answer": "fictional answer"}],
        )
        self.assertEqual(answered_question_ids(history), {"assessment-1"})
        self.assertNotIn("id", history["assessment-1"])
        self.assertEqual(answered_question_ids([{"questionId": "legacy-1"}]), {"legacy-1"})

    def test_structured_layer5_suggestion_and_stable_id(self):
        payload = synthetic_reranking()
        question = top_match_question("synthetic-user", payload)
        self.assertEqual(question["layer"], 5)
        self.assertEqual(question["text"], "How would you discuss household expenses?")
        self.assertEqual(question["section"], "finances")
        self.assertEqual(question, top_match_question("synthetic-user", payload))
        self.assertNotIn("synthetic-partner", question["id"])
        self.assertNotIn("Private fictional candidate detail", question["reasoning"])
        self.assertNotEqual(question["id"], top_match_question("other-user", payload)["id"])

    def test_legacy_layer5_and_no_match(self):
        payload = {"matches": [{"match_id": "legacy-match", "suggested_questions": ["Legacy?"]}]}
        self.assertEqual(top_match_question("user", payload)["text"], "Legacy?")
        self.assertIsNone(top_match_question("user", {"matches": []}))
        self.assertIsNone(top_match_question("user", {"matches": [{"suggested_questions": ["No ID?"]}]}))


class ActiveStreamingContractTests(unittest.TestCase):
    def test_active_pipeline_imports(self):
        module = importlib.import_module("dataflow.pipelines.streaming.streaming")
        self.assertTrue(callable(module.run_streaming_pipeline))
        from dataflow.pipelines.streaming.utils import access_secret
        self.assertTrue(callable(access_secret))

    def test_selector_uses_actual_grouped_data_and_structured_layer5(self):
        from dataflow.pipelines.streaming.transforms.next_question import SelectBestQuestionDoFn

        selector = SelectBestQuestionDoFn(project_id="synthetic", location="us-central1")
        data = {
            selector.LAYER1_TAG: [[{"layer": 1, "question_text": "Could you clarify?"}]],
            selector.LAYER2_TAG: [[{"layer": 2, "text": "What are your goals?", "priority": 1}]],
            selector.LAYER3_TAG: [[{"layer": 3, "question_text": "How do you resolve conflict?"}]],
            selector.LAYER4_TAG: [[{"layer": 4, "text": "How do you handle stress?", "priority": 1}]],
            selector.HISTORY_TAG: [{"q1": {"question": "Where?", "answer": "Sweden"}}],
            selector.reranking_results_tag: [synthetic_reranking()],
        }
        with patch.object(
            selector, "_call_llm_selector",
            return_value="How would you discuss household expenses?",
        ) as choose:
            output = list(selector.process(("synthetic-user", data)))
        self.assertEqual(len(output), 1)
        self.assertEqual(output[0]["candidate_count"], 5)
        self.assertEqual(output[0]["selected_question"]["layer"], 5)
        self.assertIn("Sweden", choose.call_args.args[1])

    def test_selector_fallback_respects_lower_numeric_priority(self):
        from dataflow.pipelines.streaming.transforms.next_question import SelectBestQuestionDoFn

        selector = SelectBestQuestionDoFn(project_id="synthetic", location="us-central1")
        data = {selector.LAYER2_TAG: [[
            {"layer": 2, "text": "Later?", "priority": 20},
            {"layer": 2, "text": "First?", "priority": 1},
        ]]}
        with patch.object(selector, "_call_llm_selector", return_value=None):
            output = list(selector.process(("synthetic-user", data)))
        main = [value for value in output if isinstance(value, dict)]
        self.assertEqual(main[0]["selected_question"]["text"], "First?")

    def test_layer4_understands_firestore_history_map(self):
        from dataflow.pipelines.streaming.transforms.next_question import Layer4CandidateDoFn

        layer = Layer4CandidateDoFn(project_id="synthetic")
        self.assertEqual(layer._get_answered_ids({"a1": {"answer": "yes"}}), {"a1"})

    def test_bounded_beam_group_contract(self):
        import apache_beam as beam
        from apache_beam.testing.util import assert_that, equal_to

        candidate = {"layer": 2, "text": "What are your goals?"}
        history = {"q1": {"answer": "Fictional answer"}}
        with beam.Pipeline(runner="DirectRunner") as pipeline:
            grouped = {
                "questions": pipeline | "Questions" >> beam.Create([("u", [candidate])]),
                "history": pipeline | "History" >> beam.Create([("u", history)]),
            } | "GroupByUser" >> beam.CoGroupByKey()
            normalized = grouped | "Normalize" >> beam.Map(
                lambda item: (
                    item[0],
                    grouped_candidates(item[1]["questions"]),
                    grouped_history(item[1]["history"]),
                )
            )
            assert_that(
                normalized,
                equal_to([("u", [candidate], [{"id": "q1", "answer": "Fictional answer"}])]),
            )


    def test_full_streaming_graph_builds_without_cloud_clients(self):
        from dataflow.pipelines.streaming.streaming import run_streaming_pipeline

        args = [
            "--project=synthetic-project",
            "--region=us-central1",
            "--runner=DirectRunner",
            "--temp_location=gs://synthetic-bucket/temp",
            "--staging_location=gs://synthetic-bucket/staging",
            "--service_account_email=synthetic@synthetic-project.iam.gserviceaccount.com",
            "--requirements_file=requirements.txt",
            "--user_profile_updated_pubsub_topic=projects/synthetic-project/topics/profile-updates",
            "--delayed_matching_pubsub_topic=projects/synthetic-project/topics/delayed-matches",
            "--pinecone_index=synthetic-index",
            "--pinecone_region=us-west1-gcp",
            "--pdf_bucket=synthetic-bucket",
            "--notification_function_url=https://example.invalid/notification",
            "--voice_agent_function_url=https://example.invalid/voice",
            "--dlq_gcs_path=gs://synthetic-bucket/dlq",
        ]
        # Construct the real graph, including an unbounded Pub/Sub source,
        # but do not launch a pipeline or execute any DoFn.setup/process.
        pipeline = run_streaming_pipeline(args + ["--adaptive_refresh_live=false"], build_only=True)
        graph = pipeline.to_runner_api()
        labels = {transform.unique_name for transform in graph.components.transforms.values()}
        self.assertIn("AssignMatchingRefreshWindows", labels)
        self.assertIn("CombineAllInputsForFinalSelection", labels)
        self.assertNotIn("SelectBestNextQuestionFirstPass", labels)
        self.assertNotIn("AdaptiveRefreshShadow", labels)
        shadow_graph = run_streaming_pipeline(args + ["--adaptive_refresh_live=false", "--adaptive_refresh_shadow=true"], build_only=True).to_runner_api()
        shadow_labels = {transform.unique_name for transform in shadow_graph.components.transforms.values()}
        self.assertIn("AdaptiveRefreshShadow", shadow_labels)
        live_graph = run_streaming_pipeline(args, build_only=True).to_runner_api()
        live_labels = {transform.unique_name for transform in live_graph.components.transforms.values()}
        self.assertIn("RunAdaptiveUserTimers", live_labels)
        self.assertIn("PublishAutomaticRefreshInterval", live_labels)
        self.assertNotIn("AssignMatchingRefreshWindows", live_labels)
        self.assertNotIn("DeleteStaleQuestionVectors", live_labels)
        self.assertNotIn("AdaptiveRefreshShadow", live_labels)
        with self.assertRaises(SystemExit):
            run_streaming_pipeline(args + ["--adaptive_refresh_shadow=true"], build_only=True)

    def test_refresh_windows_coalesce_users_without_mixing_windows(self):
        import apache_beam as beam
        from apache_beam.testing.util import assert_that, equal_to
        from apache_beam.transforms.window import FixedWindows, TimestampedValue

        with beam.Pipeline(runner="DirectRunner") as pipeline:
            users = (
                pipeline
                | beam.Create([
                    TimestampedValue("user-a", 1),
                    TimestampedValue("user-a", 3),
                    TimestampedValue("user-b", 4),
                    TimestampedValue("user-a", 16),
                ])
                | beam.WindowInto(FixedWindows(15))
                | beam.Distinct()
                | beam.Map(lambda user_id, window=beam.DoFn.WindowParam: (user_id, int(window.start)))
            )
            assert_that(users, equal_to([("user-a", 0), ("user-b", 0), ("user-a", 15)]))

    def test_rerank_requires_one_history_snapshot_and_candidate_group(self):
        from dataflow.pipelines.streaming.transforms.llm_rerank_input import FormatForLLMRerankDoFn

        transform = FormatForLLMRerankDoFn("candidates", "history")
        # A successful, empty read is valid.
        valid = list(transform.process(("u", {"candidates": [[]], "history": [{}]})))
        self.assertEqual(valid, [("u", {"candidates": [], "user_qas": {}})])
        for grouped in (
            {"candidates": [[]], "history": []},
            {"candidates": [[]], "history": [{}, {}]},
            {"candidates": [[], []], "history": [{}]},
        ):
            with self.subTest(grouped=grouped):
                outputs = list(transform.process(("u", grouped)))
                self.assertEqual(len(outputs), 1)
                self.assertEqual(outputs[0].tag, transform.OUTPUT_ERROR_TAG)

    def test_final_selection_requires_history_but_accepts_no_match(self):
        from dataflow.pipelines.streaming.transforms.final_selection_input import FlattenFinalSelectionInputDoFn

        transform = FlattenFinalSelectionInputDoFn("l1", "l2", "l3", "l4", "history", "reranked")
        grouped = {"candidates_and_history_grouped": [{"history": [{}], "l2": [[{"text": "Goals?"}]]}]}
        valid = list(transform.process(("u", grouped)))
        self.assertEqual(valid[0][1]["history"], [{}])
        self.assertEqual(valid[0][1]["reranked"], [])
        for bad in (
            {"reranked": [{"matches": []}]},
            {"candidates_and_history_grouped": [{"history": []}]},
            {"candidates_and_history_grouped": [{"history": [{}, {}]}]},
            {**grouped, "reranked": [{"matches": []}, {"matches": []}]},
        ):
            with self.subTest(grouped=bad):
                outputs = list(transform.process(("u", bad)))
                self.assertEqual(len(outputs), 1)
                self.assertEqual(outputs[0].tag, transform.OUTPUT_ERROR_TAG)


    def test_refresh_guard_rejects_older_same_and_unversioned_writes(self):
        from dataflow.pipelines.streaming.transforms.refresh_write import (
            REFRESH_WINDOW_FIELD, is_newer_refresh,
        )

        existing = {REFRESH_WINDOW_FIELD: 30_000_000}
        for version in (None, True, "45000000", 0, 15_000_000, 30_000_000):
            with self.subTest(version=version):
                self.assertFalse(is_newer_refresh(existing, version))
        self.assertTrue(is_newer_refresh(existing, 45_000_000))
        self.assertTrue(is_newer_refresh({}, None))
        self.assertTrue(is_newer_refresh({}, 15_000_000))

    def test_refresh_transaction_advances_unchanged_matches_without_side_effects(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from google.cloud import firestore
        from dataflow.pipelines.streaming.transforms.refresh_write import (
            REFRESH_WINDOW_FIELD, commit_refresh_document,
        )

        state = {REFRESH_WINDOW_FIELD: 30, "matchWriteFingerprint": "same"}
        doc_ref, db, transaction = MagicMock(), MagicMock(), MagicMock()
        db.transaction.return_value = transaction
        doc_ref.get.side_effect = lambda **kwargs: SimpleNamespace(
            exists=True, to_dict=lambda: dict(state),
        )
        transaction.set.side_effect = lambda ref, data, **kwargs: state.update(data)
        with patch.object(firestore, "transactional", lambda fn: fn):
            unchanged = commit_refresh_document(
                db, doc_ref, {"matchWriteFingerprint": "same"}, 45,
                fingerprint_field="matchWriteFingerprint",
            )
            stale = commit_refresh_document(db, doc_ref, {"matches": ["old"]}, 40)
            fresh = commit_refresh_document(db, doc_ref, {"matches": ["new"]}, 60)
        self.assertFalse(unchanged)
        self.assertFalse(stale)
        self.assertTrue(fresh)
        self.assertEqual(state[REFRESH_WINDOW_FIELD], 60)
        self.assertEqual(state["matches"], ["new"])
        doc_ref.get.assert_called_with(transaction=transaction)
        self.assertEqual(transaction.set.call_count, 2)

    def test_refresh_stamp_uses_window_end(self):
        import apache_beam as beam
        from apache_beam.testing.util import assert_that, equal_to
        from apache_beam.transforms.window import FixedWindows, TimestampedValue
        from dataflow.pipelines.streaming.transforms.refresh_metrics import StampRefreshWindowDoFn

        with beam.Pipeline(runner="DirectRunner") as pipeline:
            stamped = (
                pipeline
                | beam.Create([TimestampedValue({"user_id": "u"}, 5)])
                | beam.WindowInto(FixedWindows(15))
                | beam.ParDo(StampRefreshWindowDoFn())
            )
            assert_that(stamped, equal_to([{"user_id": "u", "refreshWindowEndMicros": 15_000_000}]))


    def test_shadow_replay_combines_occupancy_without_double_counting(self):
        from dataflow.pipelines.streaming.utils.refresh_policy import (
            empty_minute, add_minute_event, merge_minutes, finish_minute,
        )
        a, b = empty_minute(), empty_minute()
        add_minute_event(a, 1_000_000)
        add_minute_event(b, 3_000_000)
        add_minute_event(b, 16_000_000)
        report = finish_minute(merge_minutes([a, b]))
        self.assertEqual(report["events"], 3)
        self.assertEqual(report["arms"][15], {
            "refreshes": 2, "wait_us": 40_000_000, "max_wait_us": 14_000_000,
        })

    def test_shadow_learner_uses_baseline_then_learns_from_more_samples(self):
        from dataflow.pipelines.streaming.utils.refresh_policy import (
            empty_minute, add_minute_event, finish_minute, merge_reports, recommend_interval,
        )
        observation = finish_minute(add_minute_event(empty_minute(), 1_000_000))
        early = recommend_interval(merge_reports([observation] * 99))
        learned = recommend_interval(merge_reports([observation] * 100))
        self.assertEqual(early["recommended_interval_seconds"], 15)
        self.assertEqual(early["reason"], "insufficient_samples")
        self.assertEqual(learned["recommended_interval_seconds"], 2)
        self.assertEqual(learned["sample_count"], 100)
        self.assertFalse(learned["arms"][60]["eligible"])

    def test_shadow_recommendation_balances_refresh_cost_against_wait(self):
        from dataflow.pipelines.streaming.utils.refresh_policy import (
            empty_minute, add_minute_event, finish_minute, merge_reports, recommend_interval,
        )
        minute = empty_minute()
        for second in (1, 3, 5, 7, 9, 11, 13):
            add_minute_event(minute, second * 1_000_000)
        report = merge_reports([finish_minute(minute)] * 20)
        cheap = recommend_interval(report, refresh_penalty_seconds=0)
        costly = recommend_interval(report, refresh_penalty_seconds=100)
        self.assertEqual(cheap["recommended_interval_seconds"], 2)
        self.assertGreater(costly["recommended_interval_seconds"], 2)
        self.assertLessEqual(costly["arms"][costly["recommended_interval_seconds"]]["max_queue_wait_seconds"], 30)

    def test_shadow_history_deduplicates_reports_and_expires_old_data(self):
        from dataflow.pipelines.streaming.utils.refresh_policy import (
            add_report, empty_report, HISTORY_SECONDS, MICROS,
        )
        end = 900 * MICROS
        report = empty_report()
        history, changed = add_report({}, end, report)
        self.assertTrue(changed)
        history, changed = add_report(history, end, report)
        self.assertFalse(changed)
        later = end + HISTORY_SECONDS * MICROS
        history, changed = add_report(history, later, report)
        self.assertTrue(changed)
        self.assertEqual(set(history), {later})
        _, changed = add_report(history, end, report)
        self.assertFalse(changed)

    def test_shadow_pipeline_uses_only_aggregate_timing_and_keeps_baseline(self):
        import apache_beam as beam
        from apache_beam.testing.util import assert_that, equal_to
        from apache_beam.transforms.window import TimestampedValue
        from dataflow.pipelines.streaming.transforms.adaptive_refresh import AnalyzeRefreshTiming

        with beam.Pipeline(runner="DirectRunner") as pipeline:
            decisions = (
                pipeline
                | beam.Create([
                    TimestampedValue({"user_id": "fictional-a", "answer": "private"}, 1),
                    TimestampedValue({"user_id": "fictional-a", "answer": "private"}, 3),
                    TimestampedValue({"user_id": "fictional-b", "answer": "private"}, 16),
                ])
                | AnalyzeRefreshTiming()
                | beam.Map(lambda d: (d["sample_count"], d["recommended_interval_seconds"], d["mode"]))
            )
            assert_that(decisions, equal_to([(3, 15, "shadow")]))


    def test_automatic_interval_validates_freshness_and_hard_bounds(self):
        from dataflow.pipelines.streaming.utils.live_refresh_policy import valid_interval, next_deadline_us

        now = 10_000_000_000
        policy = {
            "recommended_interval_seconds": 5,
            "report_end_us": now - 1_000_000,
            "sample_count": 200,
            "estimated_relative_improvement": 0.2,
        }
        self.assertEqual(valid_interval(policy, now), 5)
        for bad in (
            None,
            {**policy, "report_end_us": now - 1801_000_000},
            {**policy, "recommended_interval_seconds": 60},
            {**policy, "sample_count": 99},
            {**policy, "estimated_relative_improvement": 0.01},
            {**policy, "estimated_relative_improvement": float("nan")},
        ):
            self.assertEqual(valid_interval(bad, now), 15)
        self.assertEqual(next_deadline_us(1_000_000, 5), 5_000_000)
        self.assertEqual(next_deadline_us(4_000_000, 30, 5_000_000), 5_000_000)

    def test_late_message_is_only_a_wakeup_not_an_answer_replay(self):
        from types import SimpleNamespace
        from dataflow.pipelines.streaming.transforms.live_refresh_scheduler import decode_request

        message = SimpleNamespace(data=b'{"user_id":"fictional","event_type":"qa_answer_updated","triggering_qa":{"qa_id":"q1","answer":"obsolete"},"published_at":"2020-01-01"}')
        self.assertEqual(decode_request(message), ("fictional", False))
        message.data = b'{"user_id":"fictional","event_type":"matching_refresh_requested"}'
        self.assertEqual(decode_request(message), ("fictional", True))

    def test_attempt_fence_rejects_superseded_and_expired_work(self):
        from datetime import datetime, timedelta, timezone
        from dataflow.pipelines.streaming.transforms.live_refresh_store import owns_attempt

        now = datetime.now(timezone.utc)
        claim = {"request_id": "new-edit", "attempt_id": "attempt-b"}
        queue = {"pending": True, "requestId": "new-edit", "attemptId": "attempt-b",
                 "leaseUntil": now + timedelta(seconds=20)}
        self.assertTrue(owns_attempt(queue, claim, now))
        self.assertFalse(owns_attempt({**queue, "requestId": "newer-edit"}, claim, now))
        self.assertFalse(owns_attempt({**queue, "attemptId": "other-attempt"}, claim, now))
        self.assertFalse(owns_attempt({**queue, "leaseUntil": now}, claim, now))
        self.assertFalse(owns_attempt({**queue, "pending": False}, claim, now))

    def test_vector_ids_and_evidence_are_generation_isolated(self):
        from dataflow.pipelines.streaming.transforms.live_refresh_worker import (
            vector_id, candidate_hit_is_current, summarize_evidence,
        )

        old = vector_id("u", "old", "q", 0)
        new = vector_id("u", "new", "q", 0)
        self.assertNotEqual(old, new)
        candidate = {"active": {"generationId": "new"}}
        self.assertFalse(candidate_hit_is_current({"user_id": "u", "generation_id": "old"}, "u", candidate))
        self.assertTrue(candidate_hit_is_current({"user_id": "u", "generation_id": "new"}, "u", candidate))
        row = {"sourceVectorId": "s", "targetVectorId": new, "matchType": "AP", "weightedScore": 0.8}
        summary = summarize_evidence([row, row])
        self.assertEqual(summary["evidenceCount"], 1)
        self.assertAlmostEqual(summary["score"], 0.8)

    def test_live_scheduler_reads_learned_policy_and_does_not_extend_pending_timer(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from dataflow.pipelines.streaming.transforms import live_refresh_scheduler as scheduler

        stage = scheduler.AdaptiveUserRefreshDoFn(SimpleNamespace(project="synthetic"))
        stage.store = MagicMock()
        stage.store.wake.return_value = True
        now = 1_000_000
        stage.store.policy_ref.return_value.get.return_value = SimpleNamespace(
            exists=True, to_dict=lambda: {
                "recommended_interval_seconds": 5, "report_end_us": now,
                "sample_count": 200, "estimated_relative_improvement": 0.2,
            },
        )
        stage.store.source.return_value = {"eligible": True}
        deadline, timer = MagicMock(), MagicMock()
        state = {"deadline": None}
        deadline.read.side_effect = lambda: state["deadline"]
        deadline.write.side_effect = lambda value: state.update(deadline=value)
        with patch.object(scheduler, "now_us", return_value=now):
            outputs = list(stage.process(("u", False), deadline=deadline, timer=timer))
            self.assertEqual(len(outputs), 1)
            self.assertEqual(state["deadline"], 5_000_000)
        with patch.object(scheduler, "now_us", return_value=4_000_000):
            self.assertEqual(list(stage.process(("u", True), deadline=deadline, timer=timer)), [])
        timer.set.assert_called_once()
        self.assertEqual(state["deadline"], 5_000_000)

    def test_timer_retries_failed_refresh_and_keeps_durable_work(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from dataflow.pipelines.streaming.transforms import live_refresh_scheduler as scheduler

        stage = scheduler.AdaptiveUserRefreshDoFn(SimpleNamespace(project="synthetic"))
        stage.store, stage.worker = MagicMock(), MagicMock()
        claim = {"user": "u", "request_id": "r", "attempt_id": "a"}
        stage.store.claim.return_value = (claim, None)
        stage.worker.refresh.side_effect = RuntimeError("synthetic failure")
        deadline, failures, timer = MagicMock(), MagicMock(), MagicMock()
        failures.read.return_value = 0
        with patch.object(scheduler, "now_us", return_value=1_000_000):
            self.assertEqual(list(stage.on_flush(user="u", deadline=deadline, failures=failures, timer=timer)), [])
        stage.store.release_failed.assert_called_once_with(claim, 5)
        deadline.write.assert_called_once_with(6_000_000)
        timer.set.assert_called_once()

    def test_transactional_finish_rejects_changed_candidate_without_writes(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from google.cloud import firestore
        from dataflow.pipelines.streaming.transforms.live_refresh_store import RefreshStore, SupersededRefresh

        db, tx = MagicMock(), MagicMock()
        db.transaction.return_value = tx
        store = RefreshStore(db)
        store.assert_claim = MagicMock()
        store.active_ref = MagicMock()
        store.active_ref.return_value.get.return_value = SimpleNamespace(
            exists=True, to_dict=lambda: {"generationId": "active"},
        )
        store.catalog_ref = MagicMock()
        store.catalog_ref.return_value.get.return_value = SimpleNamespace(
            exists=True, to_dict=lambda: {"revision": 3},
        )
        store.source = MagicMock(return_value={"eligible": True, "versions": ["edited"]})
        claim = {"user": "u", "attempt_id": "attempt", "source": {"versions": ["current"]}}
        with patch.object(firestore, "transactional", lambda fn: fn):
            with self.assertRaises(SupersededRefresh):
                store.finish(
                    claim, {"generationId": "active"}, 3,
                    {"candidate": {"versions": ["old"], "generation_id": "active"}},
                    {"matches": []}, None,
                )
        tx.set.assert_not_called()

    def test_cleanup_cannot_fence_active_generation(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from google.cloud import firestore
        from dataflow.pipelines.streaming.transforms.live_refresh_store import RefreshStore

        db, tx = MagicMock(), MagicMock()
        db.transaction.return_value = tx
        store = RefreshStore(db)
        store.vector_ref = MagicMock()
        store.vector_ref.return_value.get.return_value = SimpleNamespace(
            exists=True, to_dict=lambda: {"userId": "u", "state": "retired", "vectorIds": ["active-vector"]},
        )
        store.active_ref = MagicMock()
        store.active_ref.return_value.get.return_value = SimpleNamespace(
            exists=True, to_dict=lambda: {"generationId": "generation"},
        )
        store.queue_ref = MagicMock()
        store.queue_ref.return_value.get.return_value = SimpleNamespace(exists=False)
        with patch.object(firestore, "transactional", lambda fn: fn):
            self.assertIsNone(store.fence_cleanup("generation"))
        self.assertEqual(tx.set.call_args.args[1]["state"], "active")


    def test_renewal_cannot_extend_superseded_claim(self):
        from unittest.mock import MagicMock
        from google.cloud import firestore
        from dataflow.pipelines.streaming.transforms.live_refresh_store import RefreshStore, SupersededRefresh

        db, tx = MagicMock(), MagicMock()
        db.transaction.return_value = tx
        store = RefreshStore(db)
        claim = {"user": "u", "request_id": "r", "attempt_id": "a"}
        store.assert_claim = MagicMock(side_effect=SupersededRefresh("newer edit"))
        with patch.object(firestore, "transactional", lambda fn: fn):
            with self.assertRaises(SupersededRefresh):
                store.renew(claim)
            tx.set.assert_not_called()
            store.assert_claim.side_effect = None
            until = store.renew(claim)
        self.assertEqual(tx.set.call_args.args[1]["leaseUntil"], until)

    def test_policy_publication_cannot_overwrite_newer_report(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from google.cloud import firestore
        from dataflow.pipelines.streaming.transforms.live_refresh_store import RefreshStore

        db, tx = MagicMock(), MagicMock()
        db.transaction.return_value = tx
        store = RefreshStore(db)
        store.policy_ref = MagicMock()
        store.policy_ref.return_value.get.return_value = SimpleNamespace(
            exists=True, to_dict=lambda: {"report_end_us": 100},
        )
        with patch.object(firestore, "transactional", lambda fn: fn):
            self.assertFalse(store.publish_policy({"report_end_us": 99, "recommended_interval_seconds": 30}))
            self.assertTrue(store.publish_policy({"report_end_us": 101, "recommended_interval_seconds": 5}))
        tx.set.assert_called_once()
        self.assertEqual(tx.set.call_args.args[1]["recommended_interval_seconds"], 5)

    def test_versioned_worker_registers_vector_ids_before_upsert(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from dataflow.pipelines.streaming.transforms.live_refresh_worker import LiveRefreshWorker, NAMESPACE

        worker = LiveRefreshWorker(SimpleNamespace(project="synthetic"), MagicMock())
        worker.store = MagicMock()
        worker.parser = MagicMock()
        worker.parser._get_statements_from_llm.return_value = [
            {"facet": "attribute", "statement_text": "fictional statement"},
        ]
        worker.embedder = MagicMock()
        worker.embedder._get_embedding.return_value = [0.1, 0.2]
        worker.index = MagicMock()
        worker.heartbeat = MagicMock()
        sequence = MagicMock()
        sequence.attach_mock(worker.store.register_vectors, "register")
        sequence.attach_mock(worker.index.upsert, "upsert")
        claim = {"user": "u", "attempt_id": "generation", "source": {
            "eligible": True, "profile": {"id": "u"},
            "questions": {"q": {"question": "A question?", "answer": "Fictional answer"}},
        }}
        rows = worker.build_vectors(claim)
        self.assertEqual(len(rows), 1)
        self.assertEqual([call[0] for call in sequence.mock_calls], ["register", "upsert"])
        self.assertEqual(worker.index.upsert.call_args.kwargs["namespace"], NAMESPACE)
        self.assertNotIn("statement_text", rows[0][2])


    def test_incremental_answer_cache_reuses_unchanged_answers_and_empty_parses(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from dataflow.pipelines.streaming.transforms.live_refresh_worker import LiveRefreshWorker
        from dataflow.pipelines.streaming.utils.incremental_refresh import answer_fingerprint, embedding_recipe

        worker = LiveRefreshWorker(SimpleNamespace(project="synthetic"), MagicMock())
        worker.store, worker.index = MagicMock(), MagicMock()
        worker.heartbeat = MagicMock()
        worker.parser, worker.embedder = MagicMock(), MagicMock()
        worker.parser._get_statements_from_llm.return_value = [
            {"facet": "preference", "statement_text": "Fictional changed preference"},
        ]
        worker.embedder._get_embedding.return_value = [0.3, 0.4]
        previous = {
            "eligible": True, "generationId": "old-generation",
            "embeddingRecipe": embedding_recipe(), "vectorIds": ["old-q1", "old-q2", "deleted-q4"],
            "answerCache": [
                {"questionId": "q1", "fingerprint": answer_fingerprint("u", "q1", "Q1", "same"),
                 "vectorIds": ["old-q1"]},
                {"questionId": "q2", "fingerprint": answer_fingerprint("u", "q2", "Q2", "old"),
                 "vectorIds": ["old-q2"]},
                {"questionId": "q3", "fingerprint": answer_fingerprint("u", "q3", "Q3", "vague"),
                 "vectorIds": []},
                {"questionId": "q4", "fingerprint": answer_fingerprint("u", "q4", "Q4", "deleted"),
                 "vectorIds": ["deleted-q4"]},
            ],
        }
        worker.load_vectors = MagicMock(return_value=[
            ("old-q1", [0.1, 0.2], {"user_id": "u", "original_question_id": "q1",
                                   "facet": "attribute", "generation_id": "old-generation"}),
        ])
        claim = {"user": "u", "attempt_id": "new-generation", "source": {
            "eligible": True, "profile": {"id": "u"},
            "questions": {
                "q1": {"question": "Q1", "answer": "same"},
                "q2": {"question": "Q2", "answer": "edited"},
                "q3": {"question": "Q3", "answer": "vague"},
            },
        }}
        rows = worker.build_vectors(claim, previous)
        worker.parser._get_statements_from_llm.assert_called_once_with("Q2", "edited")
        worker.embedder._get_embedding.assert_called_once()
        worker.load_vectors.assert_called_once_with({"generationId": "old-generation", "vectorIds": ["old-q1"]})
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][1], [0.1, 0.2])
        self.assertEqual(rows[0][2]["generation_id"], "new-generation")
        self.assertNotIn(rows[0][0], previous["vectorIds"])
        self.assertEqual([entry["questionId"] for entry in claim["answer_cache"]], ["q1", "q2", "q3"])
        self.assertEqual(claim["answer_cache"][2]["vectorIds"], [])
        self.assertNotIn("edited", str(claim["answer_cache"]))

    def test_incremental_cache_is_invalidated_by_recipe_or_corrupt_manifest(self):
        from dataflow.pipelines.streaming.utils.incremental_refresh import (
            answer_fingerprint, embedding_recipe, previous_answer_entries,
        )
        fingerprint = answer_fingerprint("u", "q", "Question", "Answer")
        self.assertNotEqual(fingerprint, answer_fingerprint("other", "q", "Question", "Answer"))
        self.assertNotEqual(fingerprint, answer_fingerprint("u", "q", "Edited question", "Answer"))
        manifest = {"eligible": True, "embeddingRecipe": embedding_recipe(), "vectorIds": ["v"],
                    "answerCache": [{"questionId": "q", "fingerprint": fingerprint, "vectorIds": ["v"]}]}
        self.assertIn("q", previous_answer_entries(manifest))
        self.assertEqual(previous_answer_entries({**manifest, "embeddingRecipe": "old"}), {})
        self.assertEqual(previous_answer_entries({**manifest, "vectorIds": ["different"]}), {})
        self.assertEqual(previous_answer_entries({**manifest, "eligible": False}), {})

    def test_missing_cached_vector_is_recomputed_not_treated_as_empty(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from dataflow.pipelines.streaming.transforms.live_refresh_worker import LiveRefreshWorker
        from dataflow.pipelines.streaming.utils.incremental_refresh import answer_fingerprint, embedding_recipe

        worker = LiveRefreshWorker(SimpleNamespace(project="synthetic"), MagicMock())
        worker.store, worker.index, worker.heartbeat = MagicMock(), MagicMock(), MagicMock()
        worker.parser, worker.embedder = MagicMock(), MagicMock()
        worker.parser._get_statements_from_llm.return_value = [{"facet": "attribute", "statement_text": "fictional"}]
        worker.embedder._get_embedding.return_value = [0.1, 0.2]
        worker.load_vectors = MagicMock(side_effect=RuntimeError("missing cached vector"))
        previous = {"eligible": True, "generationId": "old", "embeddingRecipe": embedding_recipe(),
                    "vectorIds": ["missing"], "answerCache": [
                        {"questionId": "q", "fingerprint": answer_fingerprint("u", "q", "Q", "A"), "vectorIds": ["missing"]},
                    ]}
        claim = {"user": "u", "attempt_id": "new", "source": {
            "eligible": True, "profile": {"id": "u"}, "questions": {"q": {"question": "Q", "answer": "A"}},
        }}
        self.assertEqual(len(worker.build_vectors(claim, previous)), 1)
        worker.parser._get_statements_from_llm.assert_called_once_with("Q", "A")
        worker.embedder._get_embedding.assert_called_once()


    def test_query_context_invalidates_on_pool_or_scoring_changes(self):
        from dataflow.pipelines.streaming.utils.incremental_refresh import retrieval_context
        pool = {"candidate": {"active": {"generationId": "g1", "vectorIds": ["v1"]},
                              "source": {"versions": ["version-1"]}}}
        options = dict(index="idx", namespace="ns", top_k=20, preference_weight=1.0, attribute_weight=0.4)
        context = retrieval_context(pool, **options)
        self.assertEqual(context, retrieval_context(pool, **options))
        self.assertNotEqual(context, retrieval_context({}, **options))
        self.assertNotEqual(context, retrieval_context(pool, **{**options, "top_k": 10}))
        changed = {"candidate": {"active": {"generationId": "g2", "vectorIds": ["v2"]},
                                 "source": {"versions": ["version-2"]}}}
        self.assertNotEqual(context, retrieval_context(changed, **options))

    def test_query_cache_preserves_empty_hits_and_rejects_partial_expired_entries(self):
        from dataflow.pipelines.streaming.utils.incremental_refresh import restore_query_cache
        header = {"retrievalContext": "same", "queryCache": [
            {"key": "a", "sourceVectorId": "v1", "queriedAt": 100, "hitCount": 1},
            {"key": "b", "sourceVectorId": "v2", "queriedAt": 100, "hitCount": 0},
            {"key": "c", "sourceVectorId": "v3", "queriedAt": 1, "hitCount": 0},
            {"key": "d", "sourceVectorId": "v4", "queriedAt": 100, "hitCount": 1},
        ]}
        scores = [("candidate", {"evidence": [
            {"sourceVectorId": "v1", "targetVectorId": "target", "matchType": "AP", "weightedScore": 0.7},
        ]})]
        restored = restore_query_cache(header, scores, "same", 350)
        self.assertEqual(set(restored), {"a", "b"})
        self.assertEqual(restored["b"]["hits"], [])
        self.assertEqual(restored["a"]["hits"][0]["candidateId"], "candidate")
        self.assertEqual(restore_query_cache(header, scores, "different", 350), {})
        self.assertEqual(restore_query_cache(header, scores, "same", 401), {})

    def test_incremental_retrieval_remaps_cached_hit_to_new_generation(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from dataflow.pipelines.streaming.transforms.live_refresh_worker import LiveRefreshWorker, NAMESPACE
        from dataflow.pipelines.streaming.transforms.eligibility import build_pinecone_hard_filter
        from dataflow.pipelines.streaming.utils.incremental_refresh import query_vector_and_key
        args = SimpleNamespace(project="synthetic", pinecone_index="idx", top_k=20,
                               weight_preference_fulfillment=1.0, weight_attribute_similarity=0.4)
        worker = LiveRefreshWorker(args, MagicMock())
        worker.store, worker.index, worker.heartbeat = MagicMock(), MagicMock(), MagicMock()
        candidate = {"active": {"generationId": "g1", "vectorIds": ["target"]},
                     "source": {"versions": ["v1"], "profile": {"id": "c"},
                                "identity": {}, "wali": {}}}
        claim = {"user": "u", "source": {"profile": {"id": "u"}}}
        metadata = {"user_id": "u", "original_question_id": "q", "facet": "preference"}
        changed = {**metadata, "original_question_id": "new-q"}
        filters = [("PA", {**build_pinecone_hard_filter(metadata, "attribute"), "generation_id": {"$in": ["g1"]}})]
        _, key = query_vector_and_key([0.1, 0.2], metadata, 0, filters)
        import time
        original_time = int(time.time()) - 10
        worker.store.read_query_cache.return_value = {
            key: {"key": key, "queriedAt": original_time, "hitCount": 1, "hits": [
                {"candidateId": "c", "targetVectorId": "target", "matchType": "PA", "weightedScore": 0.8},
            ]},
        }
        worker.index.query.return_value = SimpleNamespace(matches=[])
        with patch("dataflow.pipelines.streaming.transforms.live_refresh_worker.is_candidate_hard_eligible", return_value=True):
            evidence, _ = worker.retrieve(claim, [
                ("new-source-id", [0.1, 0.2], metadata), ("changed-id", [0.4, 0.5], changed),
            ], {"c": candidate})
        worker.index.query.assert_called_once()
        self.assertEqual(worker.index.query.call_args.kwargs["namespace"], NAMESPACE)
        self.assertEqual(evidence["c"]["evidence"][0]["sourceVectorId"], "new-source-id")
        self.assertEqual(claim["query_cache"][0]["queriedAt"], original_time)
        self.assertEqual(claim["query_cache"][1]["hitCount"], 0)


if __name__ == "__main__":
    unittest.main()
