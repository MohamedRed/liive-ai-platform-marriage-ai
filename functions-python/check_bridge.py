"""Run in the bridge environment with no LiveKit server, media devices or credentials."""
import asyncio
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, main
from unittest.mock import AsyncMock, MagicMock, patch

from livekit import api

from video_authorization import Access, MatchVideoAuthorizationError
from video_bridge import ACTIVE, BRIDGE, Bridge, CAMERA, MIC
from video_token import admission, sign_admission


class OfflineBridgeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.rooms = [MagicMock() for _ in range(4)]
        for slot, room in enumerate(self.rooms):
            room.isconnected.return_value = True
            tracks = {kind: SimpleNamespace(source=kind, track=object(), muted=False) for kind in (MIC, CAMERA)}
            room.remote_participants = {
                slot: SimpleNamespace(identity=f"seat-{slot}", state=ACTIVE, track_publications=tracks),
            }
        self.bridge = Bridge(self.rooms)
        self.bridge.gate.renew(self.bridge.gate.clock())

    def test_token_is_for_one_room_only(self):
        key, secret = "fixture", "not-connected-to-a-live-project-or-account"
        for slot in range(4):
            grant = Access(slot, "a" * 64)
            response = admission(grant, key, secret, "wss://example.invalid")
            verified = api.TokenVerifier(key, secret).verify(response.pop("accessToken"))
            self.assertEqual(response, {"url": "wss://example.invalid", "room": verified.video.room,
                                        "seat": verified.identity, "revision": grant.revision})
            self.assertEqual(verified.identity, f"seat-{slot}")
            self.assertEqual(verified.video.room, grant.room)
            self.assertFalse(verified.video.can_publish_data)
            self.assertFalse(verified.video.can_update_own_metadata)
            self.assertFalse(verified.video.room_admin)
            self.assertEqual(verified.video.can_publish_sources, ["microphone", "camera"])
            self.assertEqual(verified.room_config.max_participants, 2)
            agents = [agent.agent_name for agent in verified.room_config.agents]
            self.assertEqual(agents, [BRIDGE] if slot == 0 else [])
        with self.assertRaises(MatchVideoAuthorizationError):
            sign_admission(Access(-1, "a" * 64), key, secret)

    async def test_waits_for_all_media_and_stops_on_a_missing_or_muted_source(self):
        for slot in range(4):
            for source in (MIC, CAMERA):
                self.setUp()
                tracks = self.rooms[slot].remote_participants[slot].track_publications
                missing = tracks.pop(source)
                self.assertFalse(self.bridge.permitted())
                self.assertFalse(self.bridge.gate.closed)
                tracks[source] = missing
                self.assertTrue(self.bridge.permitted())
                missing.muted = True
                self.assertFalse(self.bridge.permitted())
                missing.muted = False
                self.assertFalse(self.bridge.permitted())
                self.assertTrue(self.bridge.gate.closed)

    async def test_duplicate_cameras_are_not_a_valid_seat(self):
        tracks = self.rooms[1].remote_participants[1].track_publications
        tracks["duplicate"] = tracks[CAMERA]
        self.assertFalse(self.bridge.permitted())
        self.assertTrue(self.bridge.gate.closed)

    async def test_unexpected_seat_ends_session(self):
        self.assertTrue(self.bridge.permitted())
        self.rooms[3].remote_participants[3].identity = "seat-1"
        self.assertFalse(self.bridge.permitted())
        self.assertTrue(self.bridge.gate.closed)

    async def test_evidence_revocation_terminates_relay(self):
        def revoked():
            raise MatchVideoAuthorizationError()
        await asyncio.wait_for(self.bridge.run(revoked), timeout=1)
        self.assertTrue(self.bridge.gate.closed)

    async def test_media_stops_when_a_wali_leaves(self):
        for kind in (CAMERA, MIC):
            self.setUp()
            publication = SimpleNamespace(source=kind, muted=False)
            room = self.rooms[2]
            participant = room.remote_participants.pop(2)

            async def frames():
                def frame():
                    return SimpleNamespace(frame=SimpleNamespace(width=32, height=32,
                                           sample_rate=48000, num_channels=1), rotation=0)
                yield frame()
                room.remote_participants[2] = participant
                yield frame()
                yield frame()
                self.assertEqual(sink.capture_frame.call_count, 0)
                self.bridge.delivered.update(self.bridge.required)
                for key in self.bridge.required - {(0, kind)}:
                    self.assertFalse(self.bridge.media_ready(key))
                yield frame()
                room.remote_participants.clear()
                yield frame()
                room.remote_participants[2] = participant
                yield frame()

            sink = MagicMock()
            sink.aclose = AsyncMock()
            if kind == MIC:
                sink.capture_frame = AsyncMock()
            prefix = 'video_bridge.rtc.' + ('Audio' if kind == MIC else 'Video')
            with patch(prefix + 'Stream', return_value=frames()), patch(prefix + 'Source', return_value=sink), \
                    patch.object(self.bridge, "publish", new=AsyncMock(return_value=[])):
                await self.bridge.forward(0, object(), publication)
            self.assertEqual(sink.capture_frame.call_count, 1)
            self.assertTrue(self.bridge.gate.closed)

    async def test_waits_for_fresh_input_after_all_subscriptions(self):
        # Signaling is still connected and unmuted, but the other seven streams never deliver again.
        sink = MagicMock()
        sink.aclose = AsyncMock()

        async def frames():
            event = SimpleNamespace(frame=SimpleNamespace(width=32, height=32), rotation=0)
            yield event
            self.bridge.delivered.update(self.bridge.required)
            yield event
            yield event

        publication = SimpleNamespace(source=CAMERA, muted=False)
        with patch("video_bridge.rtc.VideoStream", return_value=frames()), \
                patch("video_bridge.rtc.VideoSource", return_value=sink), \
                patch.object(self.bridge, "publish", new=AsyncMock(return_value=[])):
            await self.bridge.forward(0, object(), publication)
        sink.capture_frame.assert_not_called()

    def test_any_stalled_input_ends_forwarding_even_when_access_is_renewed(self):
        for stalled in self.bridge.required:
            with self.subTest(stalled=stalled):
                bridge = Bridge(self.rooms)
                now = [100.0]
                bridge.gate.clock = lambda: now[0]
                bridge.gate.renew(now[0])
                sink = MagicMock()
                bridge.audio.add(sink)
                self.assertTrue(bridge.permitted())
                for key in bridge.required:
                    self.assertFalse(bridge.media_ready(key))
                bridge.delivered.update(bridge.required)
                self.assertFalse(bridge.media_ready())
                for key in bridge.required - {stalled}:
                    self.assertFalse(bridge.media_ready(key))
                self.assertTrue(bridge.media_ready(stalled))
                now[0] += 4.99
                bridge.gate.renew(now[0])
                for key in bridge.required - {stalled}:
                    self.assertTrue(bridge.media_ready(key))
                now[0] = 105.0
                self.assertTrue(bridge.permitted())
                self.assertFalse(bridge.media_ready(stalled))
                self.assertTrue(bridge.gate.closed)
                sink.clear_queue.assert_called_once()
                self.assertFalse(bridge.media_ready())

    def test_healthy_frames_keep_the_session_open_across_renewals(self):
        now = [self.bridge.gate.clock()]
        self.bridge.gate.clock = lambda: now[0]
        self.bridge.delivered.update(self.bridge.required)
        for _ in range(10):
            self.bridge.gate.renew(now[0])
            self.assertTrue(self.bridge.permitted())
            for key in self.bridge.required:
                self.bridge.media_ready(key)
            self.assertTrue(self.bridge.media_ready())
            now[0] += 4

    async def test_stalled_subscriptions_close_without_another_input(self):
        self.bridge.delivered.update(self.bridge.required)
        now = [self.bridge.gate.clock()]
        self.bridge.gate.clock = lambda: now[0]
        self.assertFalse(self.bridge.media_ready())
        now[0] += 3
        self.bridge.gate.renew(now[0])
        now[0] += 2
        self.assertTrue(self.bridge.permitted())

        async def monitor(_):
            await asyncio.Event().wait()

        with patch.object(self.bridge, "monitor", monitor):
            await asyncio.wait_for(self.bridge.run(lambda: None), timeout=1)
        self.assertTrue(self.bridge.gate.closed)

    async def test_publish_never_echoes_to_origin(self):
        ready = [asyncio.Event() for _ in self.rooms]
        for i, room in enumerate(self.rooms):
            publication = SimpleNamespace(sid="test", wait_for_subscription=ready[i].wait)
            room.local_participant.publish_track = AsyncMock(return_value=publication)
        with patch("video_bridge.rtc.LocalVideoTrack.create_video_track", return_value=object()):
            work = asyncio.create_task(self.bridge.publish(1, CAMERA, object()))
            ready[0].set()
            ready[2].set()
            await asyncio.sleep(0.01)
            self.assertFalse(work.done())
            ready[3].set()
            outputs = await asyncio.wait_for(work, timeout=1)
        self.assertEqual(len(outputs), 3)
        self.rooms[1].local_participant.publish_track.assert_not_called()


if __name__ == "__main__":
    main()
