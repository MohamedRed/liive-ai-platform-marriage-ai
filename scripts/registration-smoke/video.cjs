const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const { mkdtempSync, rmSync } = require('node:fs');
const { join } = require('node:path');
const { tmpdir } = require('node:os');
const { buildSync } = require('esbuild');
const { Track, RoomEvent } = require('livekit-client');

function loadSession() {
  const dir = mkdtempSync(join(tmpdir(), 'jm-video-'));
  const outfile = join(dir, 'video.cjs');
  try {
    buildSync({
      entryPoints: [join(__dirname, '../../src/sections/assistant/proposals/video-session.ts')],
      bundle: true, platform: 'node', outfile,
      alias: { 'livekit-client': require.resolve('livekit-client') },
    });
    return require(outfile);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

function fixture(seat) {
  const grant = {
    revision: 'a'.repeat(64), seat, room: 'jm-supervised-' + 'b'.repeat(64),
    accessToken: 'local-fixture', url: 'wss://video.example.invalid',
  };
  const peer = {
    identity: seat === 'seat-0' ? 'agent-fixture' : 'jm-supervised-bridge',
    isAgent: seat === 'seat-0', sid: 'first', trackPublications: new Map(),
  };
  let enabled = false;
  let active = true;
  let shown = false;
  let subscribed = 0;
  for (let i = 0; i < 4; i++) {
    if ('seat-' + i === seat) continue;
    for (const camera of [true, false]) {
      const trackName = 'seat-' + i + (camera ? '-camera' : '-mic');
      const kind = camera ? Track.Kind.Video : Track.Kind.Audio;
      peer.trackPublications.set(trackName, {
        trackName, kind, trackSid: trackName, isMuted: false,
        source: camera ? Track.Source.Camera : Track.Source.Microphone,
        setSubscribed(value) {
          assert.ok(value && enabled);
          this.track = { kind };
          subscribed++;
        },
      });
    }
  }
  const room = Object.assign(new EventEmitter(), {
    name: grant.room,
    remoteParticipants: new Map([[peer.identity, peer]]),
    connect: async (_host, _key, options) => assert.equal(options.autoSubscribe, false),
    startAudio: async () => {},
    localParticipant: {
      identity: seat, enableCameraAndMicrophone: async () => { enabled = true; },
      getTrackPublication: () => ({ track: {} }),
    },
  });
  const session = {
    grant, room, current: () => active, end: () => { active = false; },
    show: tracks => {
      assert.equal(tracks.length, 6);
      assert.equal(subscribed, 6);
      shown = true;
      room.emit(RoomEvent.ParticipantDisconnected);
    },
  };
  return { session, peer, enabled: () => enabled, shown: () => shown, subscribed: () => subscribed };
}

async function checkVideo() {
  const { checkAdmission, joinVideo } = loadSession();
  for (let i = 0; i < 4; i++) {
    const seat = 'seat-' + i;
    const scenario = fixture(seat);
    const { grant } = scenario.session;
    checkAdmission(grant, grant.revision, i >= 2);
    assert.throws(() => checkAdmission(grant, grant.revision, i < 2));
    for (const patch of [{ revision: 'c'.repeat(64) }, { seat: 'seat-4' }, { room: 'wrong' },
      { url: 'http://video.example.invalid' }, { accessToken: '' }]) {
      assert.throws(() => checkAdmission({ ...grant, ...patch }, grant.revision, i >= 2));
    }
    await joinVideo(scenario.session);
    assert.ok(scenario.shown() && !scenario.session.current());
    const stranger = fixture(seat);
    stranger.peer.identity = 'other';
    stranger.peer.isAgent = false;
    await assert.rejects(joinVideo(stranger.session));
    assert.equal(stranger.enabled(), false);
    const replaced = fixture(seat);
    replaced.session.room.startAudio = async () => { replaced.peer.sid = 'second'; };
    await assert.rejects(joinVideo(replaced.session));
    assert.equal(replaced.enabled(), false);
    const mixed = fixture(seat);
    const first = [...mixed.peer.trackPublications.values()][0];
    first.trackName = seat + '-camera';
    await assert.rejects(joinVideo(mixed.session));
    assert.equal(mixed.subscribed(), 0);
  }
  console.log('Four video roles, relay checks, subscription gating and disconnect handling passed.');
}

if (require.main === module) checkVideo().catch(() => { process.exitCode = 1; });
module.exports = { checkVideo };
