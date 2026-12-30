import type { Room, RemoteTrackPublication } from 'livekit-client';

import { RoomEvent, Track } from 'livekit-client';

export type Admission = { revision: string; seat: string; room: string; url: string; accessToken: string };

function requireValid(allowed: unknown): asserts allowed {
  if (!allowed) throw new Error('Supervised call unavailable');
}

export function checkAdmission(grant: Admission, revision: string, wali: boolean) {
  requireValid(/^[a-f0-9]{64}$/.test(revision) && grant.revision === revision);
  requireValid((wali ? ['seat-2', 'seat-3'] : ['seat-0', 'seat-1']).includes(grant.seat));
  requireValid(/^jm-supervised-[0-9a-f]{64}$/.test(grant.room));
  requireValid(typeof grant.accessToken === 'string' && grant.accessToken.trim());
  const endpoint = new URL(grant.url);
  requireValid(endpoint.protocol === 'wss:' && !endpoint.username && !endpoint.password &&
    !endpoint.search && !endpoint.hash && endpoint.pathname === '/');
}

type Session = {
  room: Room;
  grant: Admission;
  current: () => boolean;
  end: () => void;
  show: (streams: RemoteTrackPublication[]) => void;
};

const tick = () => new Promise<void>(resolve => setTimeout(resolve, 100));

export async function joinVideo({ room, grant, current, end, show }: Session) {
  const local = room.localParticipant;
  let connection: string | undefined;
  const relay = () => {
    requireValid(current() && room.name === grant.room && local.identity === grant.seat);
    const [peer] = room.remoteParticipants.values();
    requireValid(room.remoteParticipants.size === 1 && peer?.identity && peer.sid);
    requireValid(grant.seat === 'seat-0' ? peer.isAgent : peer.identity === 'jm-supervised-bridge');
    const key = JSON.stringify([peer.identity, peer.sid]);
    requireValid(!connection || connection === key);
    connection = key;
    return peer;
  };

  room.on(RoomEvent.ParticipantConnected, () => { if (room.remoteParticipants.size > 1) end(); });
  room.on(RoomEvent.ParticipantDisconnected, end);
  room.on(RoomEvent.Reconnecting, end);
  room.on(RoomEvent.Disconnected, end);
  room.on(RoomEvent.TrackUnsubscribed, end);
  room.on(RoomEvent.TrackSubscriptionFailed, end);
  room.on(RoomEvent.TrackUnpublished, end);
  room.on(RoomEvent.LocalTrackUnpublished, end);
  room.on(RoomEvent.TrackMuted, end);

  await room.connect(grant.url, grant.accessToken, { autoSubscribe: false });
  if (!current()) { await room.disconnect(); return; }
  while (!room.remoteParticipants.size) {
    requireValid(current());
    await tick();
  }
  relay();
  await room.startAudio();
  relay();
  await local.enableCameraAndMicrophone();
  if (!current()) { await room.disconnect(); return; }
  requireValid(local.getTrackPublication(Track.Source.Camera)?.track &&
    local.getTrackPublication(Track.Source.Microphone)?.track);

  let streams: RemoteTrackPublication[];
  for (;;) {
    streams = [...relay().trackPublications.values()];
    requireValid(new Set(streams.map(item => item.trackName)).size === streams.length);
    for (const stream of streams) {
      const match = /^(seat-[0-3])-(mic|camera)$/.exec(stream.trackName);
      requireValid(match && match[1] !== grant.seat && !stream.isMuted);
      requireValid(match[2] === 'camera'
        ? stream.source === Track.Source.Camera && stream.kind === Track.Kind.Video
        : stream.source === Track.Source.Microphone && stream.kind === Track.Kind.Audio);
    }
    if (streams.length === 6) break;
    await tick();
  }

  streams.forEach(item => item.setSubscribed(true));
  let live = false;
  while (current()) {
    const tracks = relay().trackPublications;
    requireValid(tracks.size === streams.length && streams.every(item =>
      tracks.get(item.trackSid) === item && !item.isMuted));
    const ready = streams.every(item => item.track && item.track.kind === item.kind);
    requireValid(!live || ready);
    if (ready && !live) {
      show(streams);
      live = true;
    }
    if (current()) await tick();
  }
}
