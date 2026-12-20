import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { doc, getDocFromServer } from 'firebase/firestore';
import { getFunctions, httpsCallable } from 'firebase/functions';

import { AUTH, FIRESTORE, firebaseApp } from 'src/lib/firebase';

export type InterviewSession = { sessionId: string; room: string; url: string; accessToken: string };
export type Proposal = { questionId: string; requestId: string; question: string; answer: string; section: string };
export type Answer = {
  question: string; answer: string; section?: string; revision?: string; confirmedAt?: unknown;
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

export async function readAnswers(uid: string): Promise<Record<string, Answer>> {
  const snapshot = await getDocFromServer(doc(FIRESTORE, 'QAS', uid));
  if (uid !== AUTH.currentUser?.uid || snapshot.metadata.hasPendingWrites ||
      !snapshot.exists() || snapshot.get('userId') !== uid) throw Error('Profile unavailable');
  return snapshot.get('questions');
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
  if (data.success !== true || data.revision !== input.requestId) throw Error('Save not acknowledged');
}
