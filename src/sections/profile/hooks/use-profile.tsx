import { getFunctions, httpsCallable } from 'firebase/functions';
import { doc, onSnapshot } from 'firebase/firestore';
import { useState, useEffect } from 'react';

import { AUTH, FIRESTORE, firebaseApp } from 'src/lib/firebase';
import { useAuthContext } from 'src/auth/hooks/use-auth-context';

export type Answer = {
  question: string;
  answer: string;
  section?: string;
  revision?: string;
  createdAt?: { seconds: number };
};
type Profile = { owner: string; name?: string; questions?: Record<string, Answer>; failed?: boolean };

function validRow(row: unknown): row is Answer {
  if (!row || typeof row !== 'object') return false;
  const { question, answer, section, revision } = row as Partial<Answer>;
  return typeof question === 'string' && !!question.trim() && typeof answer === 'string' &&
    (section === undefined || typeof section === 'string') &&
    (revision === undefined || typeof revision === 'string');
}

export function useProfile() {
  const uid: string | undefined = useAuthContext().user?.uid;
  const [profile, setProfile] = useState<Profile>();
  useEffect(() => {
    setProfile(undefined);
    const owner = AUTH.currentUser;
    if (!uid || owner?.uid !== uid) return undefined;
    let generation = 0;
    const read = httpsCallable<Record<string, never>, { userId: string; questions: Record<string, Answer> }>(
      getFunctions(firebaseApp), 'marriageFunctions-getUserQA'
    );
    const failed = () => {
      generation += 1;
      setProfile({ owner: uid, failed: true });
    };
    const options = { includeMetadataChanges: true };
    const stopInfo = onSnapshot(doc(FIRESTORE, 'USER_INFO', uid), options, snap => {
      if (snap.metadata.fromCache || snap.metadata.hasPendingWrites) {
        setProfile(previous => ({ ...previous, owner: uid, name: undefined }));
        return;
      }
      const name = snap.get('displayName');
      if (snap.get('userId') !== uid || snap.get('userMetadata.isDeleted') === true) {
        failed();
        return;
      }
      setProfile(previous => ({ ...previous, owner: uid, name: typeof name === 'string' ? name : '' }));
    }, failed);
    const stopAnswers = onSnapshot(doc(FIRESTORE, 'ANSWER_REVISIONS', uid), options, snap => {
      const current = ++generation;
      if (snap.metadata.fromCache || snap.metadata.hasPendingWrites) {
        setProfile(previous => ({ ...previous, owner: uid, questions: undefined }));
        return;
      }
      read({}).then(({ data }) => {
        if (generation !== current || owner !== AUTH.currentUser) return;
        const rows = data.questions;
        if (data.userId !== uid || !rows || typeof rows !== 'object' || Array.isArray(rows) ||
            !Object.values(rows).every(validRow)) {
          failed();
          return;
        }
        setProfile(previous => ({ ...previous, owner: uid, questions: rows }));
      }).catch(() => {
        if (generation === current && owner === AUTH.currentUser) failed();
      });
    }, failed);
    return () => { generation += 1; stopInfo(); stopAnswers(); };
  }, [uid]);
  return uid && profile?.owner === uid && AUTH.currentUser?.uid === uid ? profile : undefined;
}
