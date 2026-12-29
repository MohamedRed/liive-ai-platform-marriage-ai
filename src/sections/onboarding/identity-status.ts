import { useEffect, useState } from 'react';
import { doc, onSnapshot } from 'firebase/firestore';
import { getFunctions, httpsCallable } from 'firebase/functions';

import { AUTH, FIRESTORE, firebaseApp } from 'src/lib/firebase';

const states = ['requires_input', 'processing', 'underage', 'incomplete', 'redacted', 'canceled', 'verified'] as const;
type State = typeof states[number] | 'expired' | 'start' | 'loading' | 'error';
type Identity = { uid: string; state: State; role?: 'userId' | 'waliId' };

export function useIdentityStatus(uid: string | undefined) {
  const [identity, setIdentity] = useState<Identity>();
  useEffect(() => {
    setIdentity(undefined);
    if (!uid) return undefined;
    const error = () => setIdentity({ uid, state: 'error' });
    let timer: number | undefined;
    const unsubscribe = onSnapshot(doc(FIRESTORE, 'IDENTITY_STATUS', uid), { includeMetadataChanges: true }, (snap) => {
      window.clearTimeout(timer);
      if (snap.metadata.hasPendingWrites || snap.metadata.fromCache) {
        setIdentity(undefined);
        return;
      }
      if (!snap.exists()) {
        setIdentity({ uid, state: 'start' });
        return;
      }
      const { status, role, validUntil } = snap.data();
      if (!states.includes(status) || (role !== 'userId' && role !== 'waliId')) {
        error();
        return;
      }
      const checkExpiry = () => {
        const remaining = validUntil - Date.now();
        if (status === 'verified') {
          if (!Number.isSafeInteger(validUntil) || remaining <= 0) {
            setIdentity({ uid, state: 'expired', role });
            return;
          }
          timer = window.setTimeout(checkExpiry, Math.min(remaining, 86400000));
        }
        setIdentity({ uid, state: status, role });
      };
      checkExpiry();
    }, () => { window.clearTimeout(timer); error(); });
    return () => { window.clearTimeout(timer); unsubscribe(); };
  }, [uid]);
  if (!uid || identity?.uid !== uid) return { state: 'loading' as const, role: undefined };
  return identity;
}

export async function openVerification(uid: string) {
  const user = AUTH.currentUser;
  if (user?.uid !== uid) throw new Error('Account changed.');
  const create = httpsCallable<Record<string, never>, { status: string; url?: string }>(
    getFunctions(firebaseApp), 'identityVerificationFunctions-createIdentityVerificationSession'
  );
  const { data } = await create({});
  if (AUTH.currentUser !== user) return;
  if (data.status !== 'requires_input') return;
  const link = new URL(data.url ?? '');
  if (link.origin !== 'https://verify.stripe.com' || link.username || link.password) {
    throw new Error('Invalid verification link.');
  }
  window.location.assign(link.href);
}
