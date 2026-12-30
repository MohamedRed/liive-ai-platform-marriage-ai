"""Separate LiveKit worker. Each client can join only its own isolated room."""
import asyncio
import json
import os
import time
from datetime import timedelta

from google.cloud import firestore
from livekit import api, rtc
from livekit.agents import AgentServer, JobContext, cli

from supervision import PresenceGate
from video_authorization import authorize_supervised_video_room, parse_supervised_video_request, require, room_name
from video_token import BRIDGE

CAMERA = rtc.TrackSource.SOURCE_CAMERA
MIC = rtc.TrackSource.SOURCE_MICROPHONE
ACTIVE = rtc.ParticipantState.PARTICIPANT_STATE_ACTIVE
MAX_FRAME_GAP_SECONDS = 5


def bridge_token(revision, slot):
    return (api.AccessToken().with_identity(BRIDGE).with_ttl(timedelta(seconds=60))
            .with_grants(api.VideoGrants(room_join=True, room=room_name(revision, slot),
                                         can_publish=True, can_subscribe=True, can_publish_data=False,
                                         can_update_own_metadata=False)).to_jwt())


class Bridge:
    def __init__(self, rooms):
        self.rooms = rooms
        self.gate = PresenceGate()
        self.tasks = set()
        self.started = set()
        self.audio = set()
        self.delivered = set()
        self.subscribed_at = None
        self.last_frame = {}
        self.required = {(slot, kind) for slot in range(4) for kind in (CAMERA, MIC)}

    def stop(self, *_):
        self.gate.stop()
        for source in self.audio:
            source.clear_queue()

    def permitted(self):
        active = []
        for slot, room in enumerate(self.rooms):
            if not room.isconnected():
                continue
            for participant in room.remote_participants.values():
                if participant.identity != f"seat-{slot}":
                    self.stop()
                    return False
                publications = list(participant.track_publications.values())
                sources = {pub.source for pub in publications}
                if len(publications) != len(sources) or not sources <= {CAMERA, MIC}:
                    self.stop()
                    return False
                if (participant.state == ACTIVE and sources == {CAMERA, MIC}
                        and all(pub.track is not None and not pub.muted for pub in publications)):
                    active.append(slot)
        return self.gate.allow(active)

    def media_ready(self, received=None):
        """Require fresh inputs even if signaling still shows every track as active."""
        if self.gate.closed or self.delivered != self.required:
            return False
        now = self.gate.clock()
        if self.subscribed_at is None:
            self.subscribed_at = now
        # A late frame must never revive a stalled seat.
        if any(now - self.last_frame.get(key, self.subscribed_at) >= MAX_FRAME_GAP_SECONDS
               for key in self.required):
            self.stop()
            return False
        if received is not None:
            if received not in self.required:
                self.stop()
                return False
            self.last_frame[received] = now
        return self.last_frame.keys() == self.required

    def attach(self, room, slot):
        def subscribed(track, publication, participant):
            if self.gate.closed:
                return
            if participant.identity != f"seat-{slot}" or publication.source not in (CAMERA, MIC):
                self.stop()
                return
            key = (slot, publication.sid)
            if key in self.started:
                return
            self.started.add(key)
            task = asyncio.create_task(self.forward(slot, track, publication))
            self.tasks.add(task)
            task.add_done_callback(self.completed)

        room.on("disconnected", self.stop)
        room.on("reconnecting", self.stop)
        room.on("participant_disconnected", self.stop)
        room.on("track_subscription_failed", self.stop)
        room.on("track_muted", self.stop)
        room.on("track_unpublished", self.stop)
        room.on("track_unsubscribed", self.stop)
        room.on("track_subscribed", subscribed)
        for peer in room.remote_participants.values():
            for publication in peer.track_publications.values():
                if publication.track:
                    subscribed(publication.track, publication, peer)

    def completed(self, task):
        self.tasks.discard(task)
        if not task.cancelled():
            task.exception()
        self.stop()

    async def publish(self, slot, kind, source):
        factory = (rtc.LocalAudioTrack.create_audio_track if kind == MIC
                   else rtc.LocalVideoTrack.create_video_track)
        options = rtc.TrackPublishOptions(source=kind, simulcast=False)
        outputs = []
        publications = []
        for target, room in enumerate(self.rooms):
            if slot == target:
                continue
            track = factory(f"seat-{slot}-{'mic' if kind == MIC else 'camera'}", source)
            publication = await room.local_participant.publish_track(track, options)
            outputs.append((room.local_participant, publication.sid, track))
            publications.append(publication)
        # Each isolated destination has one subscriber. Publish concurrently
        # across sources, then wait for listeners before sending any frames.
        await asyncio.gather(*(item.wait_for_subscription() for item in publications))
        return outputs

    async def forward(self, slot, track, publication):
        audio = publication.source == MIC
        stream = rtc.AudioStream(track, capacity=1) if audio else rtc.VideoStream(track, capacity=1)
        source = None
        outputs = []
        try:
            async for event in stream:
                if self.gate.closed:
                    break
                if publication.muted or not self.permitted():
                    continue
                frame = event.frame
                if source is None:
                    if audio:
                        source = rtc.AudioSource(frame.sample_rate, frame.num_channels, queue_size_ms=40)
                        self.audio.add(source)
                    else:
                        source = rtc.VideoSource(frame.width, frame.height)
                    outputs = await self.publish(slot, publication.source, source)
                    self.delivered.add((slot, publication.source))
                    self.media_ready()
                    # Drop the frame captured before publication completed.
                    continue
                if not self.media_ready((slot, publication.source)) or not self.permitted():
                    continue
                if audio:
                    await source.capture_frame(frame)
                else:
                    source.capture_frame(frame, rotation=event.rotation)
        finally:
            self.stop()
            await stream.aclose()
            if source:
                self.audio.discard(source)
                if audio:
                    source.clear_queue()
                await asyncio.gather(*(peer.unpublish_track(sid) for peer, sid, _ in outputs),
                                     return_exceptions=True)
                await source.aclose()

    async def monitor(self, validate):
        while not self.gate.closed:
            started = time.monotonic()
            try:
                await asyncio.wait_for(asyncio.to_thread(validate), timeout=4)
            except Exception:
                self.stop()
                return
            self.gate.renew(started)
            await asyncio.sleep(2)

    async def run(self, validate):
        check = asyncio.create_task(self.monitor(validate))
        try:
            while not check.done() and not self.gate.closed:
                if self.permitted():
                    self.media_ready()
                await asyncio.sleep(0.1)
        finally:
            await self.close(check)

    async def close(self, *monitors):
        self.stop()
        tasks = [*monitors, *self.tasks]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


server = AgentServer(num_idle_processes=1, port=8091)


@server.rtc_session(agent_name=BRIDGE)
async def entrypoint(ctx: JobContext):
    require(os.environ.get("JM_IDENTITY_ENVIRONMENT") == os.environ.get("JM_SUPERVISED_VIDEO") == "sandbox")
    revision = parse_supervised_video_request(json.loads(ctx.job.metadata))
    require(ctx.job.room.name == room_name(revision, 0))
    db = firestore.Client()

    def validate():
        authorize_supervised_video_room(db, revision, None)

    rooms = [ctx.room, rtc.Room(), rtc.Room(), rtc.Room()]
    bridge = Bridge(rooms)
    try:
        await asyncio.to_thread(validate)
        for slot, room in enumerate(rooms):
            bridge.attach(room, slot)
        await ctx.connect()
        for slot in range(1, 4):
            await rooms[slot].connect(os.environ["LIVEKIT_URL"], bridge_token(revision, slot))
        await bridge.run(validate)
    finally:
        await bridge.close()
        await asyncio.gather(*(room.disconnect() for room in rooms), return_exceptions=True)
        db.close()


if __name__ == "__main__":
    cli.run_app(server)
