import type { InterviewSession, Proposal } from './api';

import { AUTH } from 'src/lib/firebase';

import { checkInterviewIdentity, confirmAnswer, readVoiceContext } from './api';

type Request = { callerIdentity: string; payload: string };
export type InterviewRoom = {
  name: string;
  localParticipant: { identity: string };
  registerRpcMethod: (method: string, handler: (request: Request) => Promise<string>) => void;
  unregisterRpcMethod: (method: string) => void;
};
export type RoomAgent = { identity: string; isAgent: boolean };
export type Review = {
  question: string; answer: string; requestId: string;
  confirm: (value: string) => Promise<void>; discard: () => void;
};

function parseProposal(payload: string): Proposal {
  const draft = JSON.parse(payload);
  if (!draft || typeof draft !== 'object' || Object.keys(draft).length !== 5 ||
      !['question', 'answer', 'section', 'questionId', 'requestId'].every(key =>
        typeof draft[key] === 'string' && draft[key].trim()) ||
      !/^[a-zA-Z0-9_-]{1,128}$/.test(draft.questionId) || draft.questionId in Object.prototype ||
      !/^[a-f0-9-]{36}$/.test(draft.requestId) || draft.question.length > 500 ||
      draft.answer.length > 2000 || draft.section.length > 80) throw Error('Invalid draft');
  return draft;
}

export function registerInterview(
  room: InterviewRoom, agent: RoomAgent, session: InterviewSession,
  show: (review: Review | null) => void, expired: () => void
) {
  const owner = AUTH.currentUser;
  const seen = new Set<string>();
  let active = true;
  let busy = false;
  let cancel: (() => void) | undefined;
  const allowed = (caller: string) => Boolean(active && owner && owner === AUTH.currentUser &&
    room.name === session.room && owner.uid === room.localParticipant.identity &&
    agent.isAgent && agent.identity && agent.identity === caller);

  room.registerRpcMethod('verify_identity', async ({ callerIdentity, payload }) => {
    if (payload !== '{}' || !allowed(callerIdentity)) return 'false';
    try {
      const verified = await checkInterviewIdentity(session.sessionId);
      return String(verified && allowed(callerIdentity));
    } catch {
      return 'false';
    }
  });

  room.registerRpcMethod('interview_profile', async ({ callerIdentity }) => {
    if (!owner || !allowed(callerIdentity)) return 'unavailable';
    try {
      const { profile } = await readVoiceContext(owner.uid, session.sessionId);
      return allowed(callerIdentity) ? profile : 'unavailable';
    } catch {
      return 'unavailable';
    }
  });

  room.registerRpcMethod('review_interview_answer', async ({ callerIdentity, payload }) => {
    if (!owner || busy || !allowed(callerIdentity)) return 'unavailable';
    busy = true;
    try {
      const draft = parseProposal(payload);
      if (seen.has(draft.requestId)) return 'unavailable';
      seen.add(draft.requestId);
      const { answers } = await readVoiceContext(owner.uid, session.sessionId);
      const current = answers.find(row => row.questionId === draft.questionId);
      if (!allowed(callerIdentity) || (current &&
          (current.question !== draft.question || current.section !== draft.section))) return 'unavailable';

      return await new Promise<string>((resolve) => {
        let open = true;
        let submitting = false;
        const deadline = Date.now() + 120000;
        const finish = (result: string) => {
          if (!open) return;
          open = false;
          clearTimeout(timer);
          cancel = undefined;
          show(null);
          resolve(result);
        };
        const timer = setTimeout(() => {
          if (!submitting) { finish('expired'); expired(); }
        }, 120000);
        cancel = () => finish('discarded');
        show({
          question: draft.question, answer: draft.answer, requestId: draft.requestId,
          discard: () => { if (!submitting) finish('discarded'); },
          async confirm(answer) {
            if (!open || submitting || !answer.trim()) return;
            if (!allowed(callerIdentity) || Date.now() >= deadline) {
              finish('expired');
              expired();
              return;
            }
            submitting = true;
            try {
              await confirmAnswer(owner.uid, {
                ...draft, source: 'voice', sessionId: session.sessionId, answer,
                expectedRevision: current ? current.revision : null,
              });
              finish('saved');
            } finally {
              submitting = false;
              if (open && Date.now() >= deadline) { finish('expired'); expired(); }
            }
          },
        });
      });
    } catch {
      return 'unavailable';
    } finally {
      busy = false;
    }
  });

  return () => {
    active = false;
    cancel?.();
    room.unregisterRpcMethod('review_interview_answer');
    room.unregisterRpcMethod('interview_profile');
    room.unregisterRpcMethod('verify_identity');
  };
}
