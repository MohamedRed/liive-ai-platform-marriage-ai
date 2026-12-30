"""Exercise the legacy event, ranking and publication paths without network access."""

import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from apache_beam.pvalue import TaggedOutput

from ..transforms import (
    common, cross_encoding, final_eligibility, network_source, profile_processing,
    reranking, scoreboard_candidates,
)
from ..transforms.live_refresh_scheduler import decode_request
from .test_network_source import preferences


def member(uid):
    return {
        "user": uid, "eligible": True, "versions": [uid, "1"],
        "identity": {"status": "verified"}, "wali": {"status": "verified", "waliId": "wali-" + uid},
        "profile": {"id": uid, "age": 27, "ageUpperBound": 28, "preferences": preferences(),
                    "aggregateLyingScore": 0.97, "campaign": "private attribution"},
        "questions": {"q": {"question": "Current question", "answer": "Current answer " + uid,
                            "aiLyingScore": 0.97, "editHistory": "private history"}},
    }


def delivery():
    return SimpleNamespace(attributes={"user_id": "a", "question_id": "q"}, data=json.dumps({
        "event_type": "qa_answer_updated", "user_id": "a",
        "triggering_qa": {"qa_id": "q", "answer": "obsolete", "question": "old"},
    }).encode())


class LegacyRankingTest(TestCase):
    def setUp(self):
        self.people = {uid: member(uid) for uid in ("a", "b", "c")}
        self.people["c"]["profile"]["blockedUserIds"] = ["a"]
        for module in (profile_processing, scoreboard_candidates, cross_encoding, reranking, final_eligibility):
            stub = patch.object(module, "current_member", side_effect=lambda db, uid: self.people[uid])
            stub.start()
            self.addCleanup(stub.stop)
        self.cross = cross_encoding.CrossEncodeDoFn("demo", "USER_INFO", "summaries")
        self.cross.db = Mock()
        self.cross.cross_encoder_model = Mock()
        self.cross.cross_encoder_model.predict.return_value = [0.5]
        self.ranker = reranking.RerankMatchesDoFn("demo", "", "", "")
        self.ranker.db = Mock()
        self.ranker.openai_client = Mock()
        self.ranker.ai_instructions = "Synthetic"
        self.ranker._get_compatibility_score_and_questions = Mock(return_value=(83, [], None))
        self.gate = final_eligibility.FinalMatchEligibilityGateDoFn("demo")
        self.gate.db = Mock()

    def test_context_rechecks_both_people_and_strips_private_metadata(self):
        from google.cloud import firestore
        from ..utils import firestore_helpers as helpers
        from ..transforms import full_answers
        db = Mock()
        self.people["a"]["questions"]["q"]["revision"] = "private"
        matches = [{"id": "b", "internal": "private"}, {"id": "b"}]
        with patch.object(firestore, "transactional", lambda func: func), patch.object(
                helpers, "network_member", side_effect=lambda db, uid, tx: self.people[uid]):
            context = helpers.context_for_matches(db, "a", matches)
            self.assertNotIn("private", str(context))
            self.assertEqual(context[2], [{"id": "b"}])
            from ..transforms.next_question import Layer3CandidateDoFn
            stage = SimpleNamespace(tokens_per_char=3, logger=Mock())
            prompt, _ = Layer3CandidateDoFn._prepare_analysis_context(stage, "owner-id", *context)
            self.assertNotIn("owner-id", prompt)
            self.assertIsInstance(json.loads(prompt)["matched_users_qa"], list)
            self.people["b"]["profile"]["pairExclusions"] = ["a"]
            self.assertEqual(helpers.context_for_matches(db, "a", matches)[1:], ({}, []))
            self.people["a"]["eligible"] = False
            self.assertEqual(helpers.context_for_matches(db, "a", matches), ({}, {}, []))
        for module, reader, element in (
            (common, common.FetchUserHistoryDoFn, {"user_id": "a"}),
            (full_answers, full_answers.FetchFullQAsDoFn, ("a", {})),
        ):
            stage = reader("demo", "QAS")
            stage.db = db
            with patch.object(module, "current_member", return_value=self.people["a"]):
                self.assertEqual(list(stage.process(element)), [])

    def test_old_payload_and_replay_read_current_record_only(self):
        parser = common.ParseFirestoreTriggerEventDoFn()
        message = delivery()
        event, = parser.process(message)
        self.assertEqual(event, {"user_id": "a", "question_id": "q"})
        self.assertEqual(decode_request(message), ("a", False))
        stage = profile_processing.FetchProfileDoFn("demo")
        self.assertIsInstance(next(stage.process(event)), TaggedOutput)
        stage.db = Mock()
        current, = stage.process(event)
        self.assertEqual(current["answer_text"], "Current answer a")
        self.assertNotIn("private", str(current))
        self.people["a"]["questions"]["q"]["answer"] = "Edited"
        self.assertEqual(next(stage.process(event))["answer_text"], "Edited")
        self.people["a"]["eligible"] = False
        self.assertEqual(list(stage.process(event)), [])
        self.people["a"]["eligible"] = True
        self.people["a"]["questions"].clear()
        self.assertEqual(list(stage.process(event)), [])

    def test_malformed_and_misrouted_events_do_not_leak(self):
        message = delivery()
        message.attributes["question_id"] = "different"
        for bad in (message, SimpleNamespace(data=b"obsolete"), None):
            output, = common.ParseFirestoreTriggerEventDoFn().process(bad)
            self.assertIsInstance(output, TaggedOutput)
            self.assertEqual(output.value, {"error": "Invalid answer routing"})
            with self.assertRaises((ValueError, AttributeError)):
                decode_request(bad)

    def candidates(self):
        fetch = scoreboard_candidates.FetchTopCandidatesDoFn("demo", top_n=1)
        fetch.db = Mock()
        collection = fetch.db.collection.return_value.document.return_value.collection.return_value
        collection.order_by.return_value.stream.return_value = [
            SimpleNamespace(id=uid, exists=True, to_dict=lambda: {"score": 0.7, "evidence_count": 1})
            for uid in ("c", "b")
        ]
        result, = fetch.process("a")
        self.assertEqual([row["matched_user_id"] for row in result[1]], ["b"])
        return result

    def encoded(self):
        (user, rows), = self.cross.process(self.candidates())
        return user, {"candidates": rows, "user_qas": {}}

    def test_exclusions_before_top_n_and_no_edit_history_penalty(self):
        ranking, = self.ranker.process(self.encoded())
        final, = self.gate.process(ranking)
        self.assertEqual(final["matches"][0]["id"], "b")
        self.assertEqual(final["matches"][0]["ai_score"], 83)
        self.assertNotIn("candidateVersions", final["matches"][0])
        self.assertEqual(self.ranker._get_compatibility_score_and_questions.call_args.args,
                         ("Q: Current question\nA: Current answer a", "Q: Current question\nA: Current answer b"))
        pairs = self.cross.cross_encoder_model.predict.call_args.args[0]
        self.assertEqual(len(pairs), 1)
        self.assertNotIn("private", str(pairs))
        self.assertNotIn("0.97", str(pairs))

    def test_candidate_edit_between_models_prevents_ranking(self):
        request = self.encoded()
        self.people["b"]["versions"] = ["b", "2"]
        ranking, = self.ranker.process(request)
        self.assertEqual(ranking["matches"], [])
        self.ranker._get_compatibility_score_and_questions.assert_not_called()

    def test_revoked_candidate_filtered_after_models_and_before_commit(self):
        ranking, = self.ranker.process(self.encoded())
        final, = self.gate.process(ranking)
        with patch.object(network_source, "network_member", side_effect=lambda db, uid, tx: self.people[uid]):
            self.assertTrue(network_source.ranking_current(None, None, final))
            self.people["b"]["versions"] = ["b", "2"]
            self.assertFalse(network_source.ranking_current(None, None, final))
            self.people["b"]["eligible"] = False
            self.assertEqual(next(self.gate.process(ranking))["matches"], [])
            self.people["a"]["versions"] = ["a", "2"]
            self.assertIsInstance(next(self.gate.process(ranking)), TaggedOutput)

    def test_incomplete_scores_do_not_create_matches(self):
        self.cross.cross_encoder_model.predict.return_value = []
        self.assertIsInstance(next(self.cross.process(self.candidates())), TaggedOutput)
        self.cross.cross_encoder_model.predict.return_value = [0.5]
        self.ranker._get_compatibility_score_and_questions.return_value = (0, [], "failure")
        error, result = self.ranker.process(self.encoded())
        self.assertIsInstance(error, TaggedOutput)
        self.assertEqual(result["matches"], [])

    def test_setup_failures_are_tagged_without_inputs(self):
        self.cross.db = None
        self.ranker.db = None
        for stage in (self.cross, self.ranker):
            error, = stage.process(("a", {"answer": "secret"}))
            self.assertIsInstance(error, TaggedOutput)
            self.assertIn("setup failed", error.value["error_message"])
            self.assertNotIn("secret", str(error.value))
