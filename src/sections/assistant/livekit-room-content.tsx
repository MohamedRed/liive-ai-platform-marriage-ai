import type { InterviewSession } from './interview/api';

import { useEffect, useState } from 'react';
import { ConnectionState } from 'livekit-client';
import {
  StartAudio, RoomAudioRenderer, useRoomContext, useVoiceAssistant, VoiceAssistantControlBar, useConnectionState,
} from '@livekit/components-react';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';

import { languages, copy, type Language } from 'src/sections/auth/firebase/registration/copy';

import { registerVoiceIdentity } from '../onboarding/voice-identity';
import { VoiceReview } from './interview/answer-review';
import { waliCopy } from './wali/copy';
import { proposalCopy } from './proposals/copy';
import { reviewCopy } from './interview/copy';

type Props = {
  session: InterviewSession | null;
  starting: boolean;
  failed: boolean;
  onOpenMatchMaking: () => void;
  onOpenMyProfile: (id?: string) => void;
  onOpenChatVideo: () => void;
  onOpenWaliCreateView: () => void;
  onOpenUserStatistics: () => void;
  onOpenUserSettings: () => void;
  onConnect: (language: Language) => void;
};

export function LivekitRoomContent({
  session, starting, failed, onConnect, onOpenMatchMaking, onOpenMyProfile, onOpenChatVideo,
  onOpenWaliCreateView, onOpenUserStatistics, onOpenUserSettings,
}: Props) {
  const connection = useConnectionState();
  const room = useRoomContext();
  const { agent } = useVoiceAssistant();
  const [language, setLanguage] = useState<Language>('en');
  const text = reviewCopy[language];
  const connected = connection === ConnectionState.Connected;

  useEffect(() => registerVoiceIdentity(room, agent), [room, agent]);
  useEffect(() => {
    const actions: Record<string, (payload: string) => void> = {
      create_profile: () => onOpenMyProfile(),
      update_profile: () => onOpenMyProfile(),
      start_chat: onOpenChatVideo,
      start_video_conference: onOpenChatVideo,
      show_matches: onOpenMatchMaking,
      manage_wali: onOpenWaliCreateView,
      show_profile_question: payload => {
        const { questionId } = JSON.parse(payload);
        if (typeof questionId !== 'string' || !/^[a-zA-Z0-9_-]{1,128}$/.test(questionId)) {
          throw Error('Invalid question');
        }
        onOpenMyProfile(questionId);
      },
    };
    for (const [name, action] of Object.entries(actions)) {
      room.registerRpcMethod(name, async ({ callerIdentity, payload }) => {
        if (!agent?.isAgent || agent.identity !== callerIdentity) return 'unavailable';
        action(payload);
        return 'opened';
      });
    }
    return () => { Object.keys(actions).forEach(method => room.unregisterRpcMethod(method)); };
  }, [room, agent, onOpenMyProfile, onOpenChatVideo, onOpenMatchMaking, onOpenWaliCreateView]);

  return (
    <>
      <VoiceReview room={room} agent={agent} session={connected ? session : null} language={language} />
      <Box lang={language} dir={language === 'ar' ? 'rtl' : 'ltr'}
        sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2, pt: 3 }}>
        {connection === ConnectionState.Disconnected ? (
          <>
            <select disabled={starting || Boolean(session)} aria-label={copy[language].language} value={language}
              onChange={event => setLanguage(event.target.value as Language)}>
              {Object.entries(languages).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
            </select>
            <Button color="primary" variant="contained" disabled={starting || Boolean(session)} onClick={() => onConnect(language)}>
              {starting || session ? text.starting : text.start}
            </Button>
            {failed && <p role="alert">{text.failed}</p>}
          </>
        ) : (
          <>
            <VoiceAssistantControlBar />
            <RoomAudioRenderer />
            <StartAudio label="Click to allow audio playback" />
          </>
        )}
      </Box>
      <Box sx={{ p: 3, display: 'flex', flexWrap: 'wrap', gap: 2, justifyContent: 'center', maxWidth: 600, mx: 'auto' }}>
        <Button color="inherit" variant="outlined" onClick={() => onOpenMyProfile()}>My profile</Button>
        <Button color="inherit" variant="outlined" onClick={onOpenMatchMaking}>{proposalCopy[language].title}</Button>
        <Button color="inherit" variant="outlined" onClick={onOpenWaliCreateView}>{waliCopy[language].title}</Button>
        <Button color="inherit" variant="outlined" onClick={onOpenUserStatistics}>Statistics</Button>
        <Button color="inherit" variant="outlined" onClick={onOpenUserSettings}>Settings</Button>
      </Box>
    </>
  );
}
