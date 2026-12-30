import type { InterviewSession } from './interview/api';
import type { HomeProps } from './account-home';

import { useEffect } from 'react';
import { ConnectionState, Track } from 'livekit-client';
import {
  StartAudio, RoomAudioRenderer, useRoomContext, useVoiceAssistant, useConnectionState,
  DisconnectButton, TrackToggle, useLocalParticipant, BarVisualizer,
} from '@livekit/components-react';

import { AUTH } from 'src/lib/firebase';
import { AccountHome } from './account-home';
import { accountCopy } from './account-copy';
import { VoiceReview } from './interview/answer-review';

export function LivekitRoomContent({ session, ...props }: HomeProps & { session: InterviewSession | null }) {
  const connection = useConnectionState();
  const room = useRoomContext();
  const { agent, state, audioTrack } = useVoiceAssistant();
  const { isMicrophoneEnabled } = useLocalParticipant();
  const { language, open } = props;
  const text = accountCopy[language];
  const connected = connection === ConnectionState.Connected;

  useEffect(() => {
    if (!session || !connected || !agent?.isAgent) return undefined;
    const owner = AUTH.currentUser;
    const actions: Record<string, (payload: string) => void> = {
      create_profile: () => open('profile'),
      update_profile: () => open('profile'),
      start_chat: () => open('introductions'),
      start_video_conference: () => open('introductions'),
      show_matches: () => open('introductions'),
      manage_wali: () => open('wali'),
      show_profile_question: payload => {
        const { questionId } = JSON.parse(payload);
        if (typeof questionId !== 'string' || !/^[a-zA-Z0-9_-]{1,128}$/.test(questionId)) {
          throw Error('Invalid question');
        }
        open('profile', questionId);
      },
    };
    for (const [name, action] of Object.entries(actions)) {
      room.registerRpcMethod(name, async ({ callerIdentity, payload }) => {
        if (!owner || owner !== AUTH.currentUser || room.localParticipant.identity !== owner.uid ||
            room.name !== session.room || room.state !== ConnectionState.Connected ||
            agent.identity !== callerIdentity || room.remoteParticipants.get(callerIdentity)?.sid !== agent.sid ||
            document.querySelector('dialog[open]')) return 'unavailable';
        try {
          action(payload);
          return 'opened';
        } catch {
          return 'unavailable';
        }
      });
    }
    return () => { Object.keys(actions).forEach(method => room.unregisterRpcMethod(method)); };
  }, [room, agent, open, session, connected]);

  const controls = (
    <div className="jm-live">
      <TrackToggle source={Track.Source.Microphone} showIcon={false} disabled={!connected}>
        {isMicrophoneEnabled ? text.mute : text.unmute}
      </TrackToggle>
      <DisconnectButton>{text.leave}</DisconnectButton>
    </div>
  );

  return (
    <>
      <VoiceReview room={room} agent={agent} session={connected ? session : null} language={language}
        controls={controls} />
      <AccountHome {...props} starting={props.starting || !!session} controls={
        connection !== ConnectionState.Disconnected && (
          <>
            {audioTrack && <BarVisualizer state={state} barCount={7} trackRef={audioTrack} style={{ height: '64px' }} />}
            {controls}
            <RoomAudioRenderer />
            <StartAudio label={text.audio} />
          </>
        )
      } />
    </>
  );
}
