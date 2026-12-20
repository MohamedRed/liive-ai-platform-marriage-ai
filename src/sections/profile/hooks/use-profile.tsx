import type { UserInfo, QuestionsAnswers } from '@livve-1/database-types';

import { doc, onSnapshot } from 'firebase/firestore';
import { useState, useEffect } from 'react';

import { FIRESTORE } from 'src/lib/firebase';
import { useAuthContext } from 'src/auth/hooks';

type Profile = { owner: string; info?: UserInfo | null; qas?: QuestionsAnswers | null; error?: Error };

export function useProfile() {
  const uid = useAuthContext().user?.uid;
  const [profile, setProfile] = useState<Profile>();

  useEffect(() => {
    setProfile(undefined);
    if (!uid) return undefined;
    const failed = (error: Error) => setProfile({ owner: uid, error });
    const stopInfo = onSnapshot(doc(FIRESTORE, 'USER_INFO', uid), snap => {
      setProfile(previous => ({ ...previous, owner: uid, info: snap.exists() ? snap.data() as UserInfo : null }));
    }, failed);
    const stopAnswers = onSnapshot(doc(FIRESTORE, 'QAS', uid), { includeMetadataChanges: true }, snap => {
      if (snap.metadata.fromCache || snap.metadata.hasPendingWrites) return;
      setProfile(previous => ({ ...previous, owner: uid, qas: snap.exists() ? snap.data() as QuestionsAnswers : null }));
    }, failed);
    return () => { stopInfo(); stopAnswers(); };
  }, [uid]);

  const current = profile?.owner === uid ? profile : undefined;
  return {
    userInfo: current?.info ?? null, qas: current?.qas ?? null, profileError: current?.error ?? null,
    profileLoading: Boolean(uid && !current?.error && (current?.info === undefined || current.qas === undefined)),
    profileEmpty: current?.info === null && current.qas === null,
  };
}
