"""Run in the bridge environment with no LiveKit server, media devices or credentials."""
import asyncio
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, main
from unittest.mock import AsyncMock, MagicMock, patch

from livekit import api

from video_authorization import Access, MatchVideoAuthorizationError
from video_bridge import ACTIVE, BRIDGE, Bridge, CAMERA, MIC
from video_token import sign_admission


class OfflineBridgeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.rooms = [MagicMock() for _ in range(4)]
        for slot, room in enumerate(self.rooms):
            room.isconnected.return_value = True
            room.remote_participants = {slot: SimpleNamespace(identity=f"seat-{slot}", state=ACTIVE)}
        self.bridge = Bridge(self.rooms)
        self.bridge.gate.renew(self.bridge.gate.clock())

    def test_token_is_for_one_room_only(self):
        key, secret = "fixture", "not-connected-to-a-live-project-or-account"
        for slot in range(4):
            grant = Access(slot, "a" * 64)
            verified = api.TokenVerifier(key, secret).verify(sign_admission(grant, key, secret))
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

    async def test_publish_never_echoes_to_origin(self):
        for room in self.rooms:
            room.local_participant.publish_track = AsyncMock(return_value=SimpleNamespace(sid="test"))
        with patch("video_bridge.rtc.LocalVideoTrack.create_video_track", return_value=object()):
            outputs = await self.bridge.publish(1, CAMERA, object())
        self.assertEqual(len(outputs), 3)
        self.rooms[1].local_participant.publish_track.assert_not_called()


if __name__ == "__main__":
    main()
