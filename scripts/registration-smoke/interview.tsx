import { useState } from 'react';
import { AUTH } from '../../src/lib/firebase';
import { startInterview, type InterviewSession } from '../../src/sections/assistant/interview/api';
import { VoiceReview } from '../../src/sections/assistant/interview/answer-review';

type Handler = (request: { callerIdentity: string; payload: string }) => Promise<string>;
const methods = new Map<string, Handler>();
const agent = { identity: 'synthetic-agent', isAgent: true };
const room = {
  name: '', localParticipant: { identity: '' },
  registerRpcMethod(name: string, handler: Handler) { methods.set(name, handler); },
  unregisterRpcMethod(name: string) { methods.delete(name); },
};

export function InterviewHarness() {
  const [session, setSession] = useState<InterviewSession | null>(null);
  Object.assign(window, {
    interviewReady: () => methods.has('review_interview_answer'),
    invoke: (name: string, value: unknown, callerIdentity = agent.identity) =>
      methods.get(name)!({ callerIdentity, payload: JSON.stringify(value) }),
    async verifyInRoom(identity: string, roomName: string) {
      const saved = [room.localParticipant.identity, room.name];
      room.localParticipant.identity = identity;
      room.name = roomName;
      try {
        return await methods.get('verify_identity')!({ callerIdentity: agent.identity, payload: '{}' });
      } finally {
        [room.localParticipant.identity, room.name] = saved;
      }
    },
    endInterview() {
      const handler = methods.get('verify_identity')!;
      Object.assign(window, {
        verifyAfterClose: () => handler({ callerIdentity: agent.identity, payload: '{}' }),
        voiceMethods: () => methods.size,
      });
      setSession(null);
    },
  });
  async function start() {
    const next = await startInterview('en');
    room.name = next.room;
    room.localParticipant.identity = AUTH.currentUser!.uid;
    setSession(next);
  }
  return (
    <>
      <button type="button" onClick={start}>Start test interview</button>
      <VoiceReview room={room} agent={agent} session={session} language="en" />
    </>
  );
}
