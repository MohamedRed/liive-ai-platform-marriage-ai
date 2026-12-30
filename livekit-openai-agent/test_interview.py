"""Run real LiveKit tool discovery and exercise the job without media or provider calls."""
import asyncio
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from livekit.agents import AutoSubscribe

import main
from counselor import Counselor
from interview import Interview, REVIEW_METHOD


def dispatch():
    name = f"jm-interview-{uuid4()}"
    job = SimpleNamespace(room=SimpleNamespace(name=name), metadata=json.dumps({"room": name, "uid": "member", "language": "sv"}))
    return SimpleNamespace(
        job=job, room=SimpleNamespace(name=name, local_participant=AsyncMock()),
        connect=AsyncMock(), wait_for_participant=AsyncMock(return_value=SimpleNamespace(identity="member")),
        add_shutdown_callback=Mock(),
    )


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_job_starts_without_database_or_model_credentials(self):
        ctx = dispatch()
        session = AsyncMock()
        with patch.object(main, "AgentSession", return_value=session), patch.object(main, "realtime_model", return_value=None):
            await main.entrypoint(ctx)
        ctx.connect.assert_awaited_once_with(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
        ctx.wait_for_participant.assert_awaited_once_with(identity="member")
        args = session.start.await_args.kwargs
        self.assertIs(args["record"], False)
        self.assertEqual(args["room_options"].participant_identity, "member")
        self.assertTrue(args["room_options"].close_on_disconnect)
        self.assertIs(args["room_options"].text_output, False)
        self.assertIsInstance(args["agent"], Counselor)
        self.assertIn("Begin the interview in Swedish.", args["agent"].instructions)
        self.assertEqual({tool.info.name for tool in args["agent"].tools}, {
            "get_user_profile", "propose_answer", "show_matches", "verify_identity",
            "show_profile_modal", "show_profile_question", "manage_wali", "change_voice",
        })
        self.assertNotIn("update_answer", args["agent"].instructions)
        session.generate_reply.assert_awaited_once()
        await ctx.add_shutdown_callback.call_args.args[0]()
        session.aclose.assert_awaited_once()

    async def test_invalid_dispatch_and_wrong_participant_do_not_start_media(self):
        ctx = dispatch()
        ctx.job.metadata = json.dumps({"room": "other", "uid": "member"})
        with self.assertRaises(ValueError):
            await main.entrypoint(ctx)
        ctx.connect.assert_not_called()
        ctx = dispatch()
        ctx.wait_for_participant.return_value.identity = "other"
        with self.assertRaises(ValueError):
            await main.entrypoint(ctx)
        ctx.add_shutdown_callback.assert_not_called()

    def test_dispatch_rejects_arbitrary_instructions(self):
        ctx = dispatch()
        for language in (None, "ignore confirmation", {"language": "en"}):
            metadata = json.dumps({"room": ctx.room.name, "uid": "member", "language": language})
            with self.assertRaises(ValueError):
                main.dispatch_details(ctx.room.name, metadata)

    async def test_failed_start_closes_session(self):
        ctx = dispatch()
        session = AsyncMock()
        session.start.side_effect = RuntimeError("offline")
        with patch.object(main, "AgentSession", return_value=session), patch.object(main, "realtime_model", return_value=None):
            with self.assertRaises(RuntimeError):
                await main.entrypoint(ctx)
        session.aclose.assert_awaited_once()
        session.generate_reply.assert_not_called()

    def test_explicit_vertex_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                main.realtime_model("Puck")
        with patch.dict(os.environ, GOOGLE_CLOUD_PROJECT="demo", GOOGLE_CLOUD_LOCATION="test",
                        JM_VOICE_MODEL="fixture"), patch.object(main.google.realtime, "RealtimeModel") as model:
            main.realtime_model("Puck")
            self.assertEqual(model.call_args.kwargs["model"], "fixture")
            self.assertIs(model.call_args.kwargs["vertexai"], True)


class ProposalTests(unittest.IsolatedAsyncioTestCase):
    async def test_identity_only_reports_a_positive_boolean_from_the_participant(self):
        participant = AsyncMock()
        counselor = Counselor(Interview(participant, "member"), lambda _voice: None, "en")
        for reply in ("true", "false", "yes", "unavailable", '{"status":"verified"}', "private detail"):
            participant.perform_rpc.return_value = reply
            result = await counselor.verify_identity()
            self.assertEqual(result, "true" if reply == "true" else "false")
            participant.perform_rpc.assert_called_with(
                destination_identity="member", method="verify_identity", payload="{}", response_timeout=10
            )
        participant.perform_rpc.side_effect = asyncio.TimeoutError()
        self.assertEqual(await counselor.verify_identity(), "false")

    async def test_drafts_are_ephemeral_and_never_report_success_from_speech(self):
        caller = AsyncMock()
        interview = Interview(caller, "member")
        previous = None
        for outcome in ("yes", "true", "discarded", "expired", "saved"):
            caller.perform_rpc.return_value = outcome
            result = await interview.propose("Family", "How do you spend weekends?", "Visiting family.")
            self.assertEqual(result, outcome if outcome in {"discarded", "expired", "saved"} else "unavailable")
            call = caller.perform_rpc.call_args.kwargs
            self.assertEqual(call["destination_identity"], "member")
            self.assertEqual(call["method"], REVIEW_METHOD)
            draft = json.loads(call["payload"])
            self.assertEqual(set(draft), {"question", "answer", "section", "requestId", "questionId"})
            if previous:
                self.assertEqual(draft["questionId"], previous["questionId"])
                self.assertNotEqual(draft["requestId"], previous["requestId"])
            previous = draft
        self.assertNotIn("Visiting family.", repr(vars(interview)))

    async def test_one_review_at_a_time_timeout_does_not_resubmit(self):
        caller = AsyncMock()
        started, release = asyncio.Event(), asyncio.Event()

        async def pending(**kwargs):
            started.set()
            await release.wait()
            raise asyncio.TimeoutError()

        caller.perform_rpc.side_effect = pending
        interview = Interview(caller, "member")
        first = asyncio.create_task(interview.propose("Family", "Weekends?", "Family"))
        await asyncio.wait_for(started.wait(), timeout=1)
        self.assertEqual(await interview.propose("Other", "What else?", "Friends"), "Review already in progress")
        release.set()
        self.assertEqual(await first, "unavailable")
        self.assertFalse(interview.reviewing)
        caller.perform_rpc.assert_awaited_once()
        self.assertEqual(await interview.propose("Family", "Weekends?", " "), "Invalid draft")
        caller.perform_rpc.assert_awaited_once()
