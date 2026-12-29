import type { VideoRequest } from './match-making';

import { useEffect, useRef, useState } from 'react';
import { onAuthStateChanged } from 'firebase/auth';
import { getFunctions, httpsCallable } from 'firebase/functions';
import { Room, RoomEvent, Track } from 'livekit-client';

import { AUTH, firebaseApp } from 'src/lib/firebase';

import { proposalCopy } from './proposals/copy';
import { videoCopy } from './proposals/video-copy';

import './interview/review.css';
import './proposals/styles.css';

type Admission = { url: string; accessToken: string; room: string };
type Status = 'note' | 'waiting' | 'active' | 'ended' | 'failed';

export function ChatVideo({ request, onClose }: { request: VideoRequest; onClose: () => void }) {
  const { uid, revision, language } = request;
  const text = videoCopy[language];
  const dialog = useRef<HTMLDialogElement>(null);
  const media = useRef<HTMLDivElement>(null);
  const roomRef = useRef<Room>();
  const [status, setStatus] = useState<Status>('note');
  const connected = status === 'waiting' || status === 'active';

  function leave() {
    const room = roomRef.current;
    roomRef.current = undefined;
    if (!room) return;
    for (const publication of room.localParticipant.trackPublications.values()) {
      publication.track?.stop();
    }
    media.current?.replaceChildren();
    void room.disconnect();
  }

  useEffect(() => {
    const modal = dialog.current!;
    modal.showModal();
    function end() {
      leave();
      setStatus('ended');
    }
    const stop = onAuthStateChanged(AUTH, user => { if (user?.uid !== uid) end(); });
    const hidden = () => { if (document.hidden) end(); };
    document.addEventListener('visibilitychange', hidden);
    window.addEventListener('pagehide', end);
    return () => {
      stop();
      leave();
      modal.close();
      document.removeEventListener('visibilitychange', hidden);
      window.removeEventListener('pagehide', end);
    };
  }, [uid]);

  useEffect(() => {
    if (status !== 'waiting') return undefined;
    const timer = window.setTimeout(() => { leave(); setStatus('ended'); }, 120_000);
    return () => window.clearTimeout(timer);
  }, [status]);

  async function join() {
    if (status !== 'note' || roomRef.current || document.hidden || AUTH.currentUser?.uid !== uid) return;
    const room = new Room();
    roomRef.current = room;
    setStatus('waiting');
    const current = () => roomRef.current === room && AUTH.currentUser?.uid === uid && !document.hidden;
    const end = () => {
      if (roomRef.current === room) {
        leave();
        setStatus('ended');
      }
    };
    try {
      const admit = httpsCallable<{ revision: string }, Admission>(getFunctions(firebaseApp), 'livekitToken');
      const { data } = await admit({ revision });
      if (!current()) return;
      if (!/^jm-supervised-[0-9a-f]{64}$/.test(data.room) || !data.accessToken ||
          new URL(data.url).protocol !== 'wss:') throw Error('Invalid admission');
      room.on(RoomEvent.Reconnecting, end);
      room.on(RoomEvent.Disconnected, end);
      room.on(RoomEvent.ParticipantDisconnected, end);
      room.on(RoomEvent.TrackSubscribed, (track, publication) => {
        if (!current()) return;
        const match = /^seat-([0-3])-(mic|camera)$/.exec(publication.trackName);
        if (!match) { end(); return; }
        const element = track.attach();
        if (track.kind === Track.Kind.Video) {
          element.setAttribute('aria-label', Number(match[1]) < 2 ? text.participant : text.wali);
        }
        media.current?.appendChild(element);
        setStatus('active');
      });
      room.on(RoomEvent.TrackUnsubscribed, track => track.detach().forEach(node => node.remove()));
      await room.connect(data.url, data.accessToken);
      if (!current() || room.name !== data.room) { await room.disconnect(); return; }
      await room.startAudio();
      if (!current()) return;
      await room.localParticipant.enableCameraAndMicrophone();
      if (!current()) { await room.disconnect(); return; }
      const local = room.localParticipant.getTrackPublication(Track.Source.Camera)?.track;
      if (local) {
        const self = local.attach();
        self.muted = true;
        self.setAttribute('aria-label', text.you);
        media.current?.prepend(self);
      }
    } catch {
      if (roomRef.current === room) {
        leave();
        setStatus('failed');
      }
    }
  }

  return (
    <dialog ref={dialog} className="jm-review" lang={language} dir={language === 'ar' ? 'rtl' : 'ltr'}
      aria-labelledby="jm-video-heading" onCancel={onClose}>
      <h1 id="jm-video-heading">{proposalCopy[language].video}</h1>
      <p role={status === 'failed' ? 'alert' : 'status'}>{text[status]}</p>
      <div ref={media} className="jm-video" />
      <footer>
        {status === 'note' && <button onClick={join}>{text.join}</button>}
        <button onClick={() => { leave(); onClose(); }}>{connected ? text.leave : proposalCopy[language].close}</button>
      </footer>
    </dialog>
  );
}
