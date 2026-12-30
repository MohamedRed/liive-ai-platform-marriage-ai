import type { InterviewSession } from '../interview/api';
import type { VideoRequest } from '../match-making';
import type { Panel } from '../account-home';

import { useState, useEffect, useCallback, useRef } from 'react';
import { LiveKitRoom } from '@livekit/components-react';
import { Room, RoomEvent } from 'livekit-client';
import '@livekit/components-styles';

import { entryLanguage } from 'src/sections/auth/firebase/registration/access';

import { startInterview } from '../interview/api';
import { ChatVideo } from '../chat-video';
import { MatchMaking } from '../match-making';
import { UserProfile } from '../user-profile';
import { WaliCreateView } from '../wali-create-view';
import { LivekitRoomContent } from '../livekit-room-content';
import { UserStatistics } from '../user-statistics';
import { UserSettings } from '../user-settings';

export function AssistantView() {
  const [language, changeLanguage] = useState(entryLanguage);
  const [session, setSession] = useState<InterviewSession | null>(null);
  const [starting, setStarting] = useState(false);
  const [failed, setFailed] = useState(false);
  const busy = useRef(false);
  const [panel, setPanel] = useState<{ name: Panel; questionId?: string }>();
  const [video, setVideo] = useState<VideoRequest>();
  const [room] = useState(() => new Room());
  const open = useCallback((name: Panel, questionId?: string) => {
    setPanel(current => current ?? { name, questionId });
  }, []);
  const close = useCallback(() => setPanel(undefined), []);

  async function connect() {
    if (busy.current || session || video) return;
    busy.current = true;
    setStarting(true);
    setFailed(false);
    try {
      setSession(await startInterview(language));
    } catch {
      setFailed(true);
    } finally {
      busy.current = false;
      setStarting(false);
    }
  }

  useEffect(() => {
    const disconnected = () => setSession(null);
    room.on(RoomEvent.Disconnected, disconnected);
    return () => {
      room.off(RoomEvent.Disconnected, disconnected);
      void room.disconnect();
    };
  }, [room]);

  return (
    <>
      <LiveKitRoom room={room} serverUrl={session?.url} token={session?.accessToken}
        connect={Boolean(session)} audio style={{ display: 'contents' }}
        onError={() => { setFailed(true); setSession(null); }}>
        <LivekitRoomContent {...{ language, changeLanguage, session, starting, failed, connect, open }} />
      </LiveKitRoom>
      {video && <ChatVideo request={video} onClose={() => setVideo(undefined)} />}
      <MatchMaking isOpen={panel?.name === 'introductions'} initialLanguage={language} onClose={close}
        onVideo={session || starting || import.meta.env.VITE_JM_SUPERVISED_VIDEO !== 'sandbox' ? undefined : request => {
          close();
          setVideo(request);
        }} />
      <UserProfile questionId={panel?.questionId} language={language} isOpen={panel?.name === 'profile'} onClose={close} />
      <WaliCreateView language={language} isOpen={panel?.name === 'wali'} onClose={close} />
      <UserStatistics initialLanguage={language} isOpen={panel?.name === 'progress'} onClose={close} />
      <UserSettings initialLanguage={language} isOpen={panel?.name === 'settings'} onClose={close} />
    </>
  );
}
