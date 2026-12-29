import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { getFunctions, httpsCallable } from 'firebase/functions';

import { AUTH, firebaseApp } from 'src/lib/firebase';
import { refreshProposals } from '../proposals/service';

export type InterviewSession = { sessionId: string; room: string; url: string; accessToken: string };
export type Proposal = { questionId: string; requestId: string; question: string; answer: string; section: string };
type VoiceContext = {
  profile: string;
  answers: Array<{ questionId: string; question: string; section?: string; revision: string }>;
};

export async function startInterview(language: Language) {
  const user = AUTH.currentUser;
  if (!user) throw Error('Sign in required');
  await user.getIdToken(true);
  if (user !== AUTH.currentUser) throw Error('Account changed');
  const create = httpsCallable<{ language: Language }, InterviewSession>(
    getFunctions(firebaseApp), 'marriageFunctions-startVoiceInterview'
  );
  const { data } = await create({ language });
  if (user !== AUTH.currentUser || !data.sessionId || !data.accessToken ||
      !data.room.startsWith('jm-interview-') || new URL(data.url).protocol !== 'wss:') {
    throw Error('Interview unavailable');
  }
  return data;
}

export async function checkInterviewIdentity(sessionId: string) {
  const check = httpsCallable<{ sessionId: string }, { verified: boolean }>(
    getFunctions(firebaseApp), 'marriageFunctions-checkInterviewIdentity'
  );
  const { data } = await check({ sessionId });
  return data.verified === true;
}

export async function readVoiceContext(uid: string, sessionId: string): Promise<VoiceContext> {
  const owner = AUTH.currentUser;
  if (!owner || owner.uid !== uid || !sessionId) throw Error('Account changed');
  const read = httpsCallable<{ sessionId: string }, VoiceContext>(
    getFunctions(firebaseApp), 'marriageFunctions-getReviewableAnswers'
  );
  const { data } = await read({ sessionId });
  if (owner !== AUTH.currentUser || !Array.isArray(data.answers) || typeof data.profile !== 'string' ||
      new TextEncoder().encode(data.profile).length > 14000) throw Error('Profile unavailable');
  return data;
}

type Confirmation = {
  questionId: string; requestId: string; expectedRevision: string | null; answer: string;
} & ({ source: 'voice'; sessionId: string; section: string; question: string } | { source: 'profile' });

export async function confirmAnswer(uid: string, input: Confirmation) {
  if (uid !== AUTH.currentUser?.uid) throw Error('Account changed');
  const submit = httpsCallable<Confirmation & { confirmed: true }, { success: boolean; revision: string }>(
    getFunctions(firebaseApp), 'marriageFunctions-updateUserAnswers'
  );
  const { data } = await submit({ ...input, confirmed: true });
  if (AUTH.currentUser?.uid !== uid || data.success !== true || data.revision !== input.requestId) {
    throw Error('Save not acknowledged');
  }
  refreshProposals(uid);
}
