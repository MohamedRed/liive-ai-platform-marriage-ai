import { useEffect, useState } from 'react';
import { doc, onSnapshot } from 'firebase/firestore';
import { getFunctions, httpsCallable } from 'firebase/functions';

import { AUTH, FIRESTORE, firebaseApp } from 'src/lib/firebase';

const states = ['start', 'requires_input', 'processing', 'underage', 'incomplete', 'redacted', 'canceled', 'verified'] as const;
type State = typeof states[number] | 'expired' | 'loading' | 'error';
type Identity = { uid: string; state: State; role?: 'userId' | 'waliId' };

export function useIdentityStatus(uid: string | undefined) {
  const [identity, setIdentity] = useState<Identity>();
  useEffect(() => {
    setIdentity(undefined);
    if (!uid) return undefined;
    const error = () => setIdentity({ uid, state: 'error' });
    let timer: number | undefined;
    let expires: number | undefined;
    const checkExpiry = () => {
      window.clearTimeout(timer);
      if (expires === undefined) return;
      const remaining = expires - Date.now();
      if (remaining <= 0) {
        setIdentity(current => current?.uid === uid && current.state === 'verified'
          ? { ...current, state: 'expired' } : current);
        expires = undefined;
        return;
      }
      timer = window.setTimeout(checkExpiry, Math.min(remaining, 86400000));
    };
    const clearExpiry = () => {
      expires = undefined;
      window.clearTimeout(timer);
    };
    window.addEventListener('pageshow', checkExpiry);
    document.addEventListener('visibilitychange', checkExpiry);
    const unsubscribe = onSnapshot(doc(FIRESTORE, 'IDENTITY_STATUS', uid), { includeMetadataChanges: true }, (snap) => {
      clearExpiry();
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
      if (status === 'verified') {
        if (!Number.isSafeInteger(validUntil) || validUntil <= Date.now()) {
          setIdentity({ uid, state: 'expired', role });
          return;
        }
        expires = validUntil;
      }
      setIdentity({ uid, state: status, role });
      checkExpiry();
    }, () => { clearExpiry(); error(); });
    return () => {
      window.removeEventListener('pageshow', checkExpiry);
      document.removeEventListener('visibilitychange', checkExpiry);
      clearExpiry();
      unsubscribe();
    };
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
