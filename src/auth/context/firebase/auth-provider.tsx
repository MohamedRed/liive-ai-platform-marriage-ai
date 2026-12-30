import { doc, getDoc } from 'firebase/firestore';
import { getFunctions, httpsCallable } from 'firebase/functions';
import { onAuthStateChanged } from 'firebase/auth';
import { useRef, useMemo, useEffect, useCallback } from 'react';

import { useSetState } from 'src/hooks/use-set-state';

import axios from 'src/utils/axios';

import { AUTH, FIRESTORE, firebaseApp } from 'src/lib/firebase';

import { AuthContext } from '../auth-context';

import type { AuthState } from '../../types';

// ----------------------------------------------------------------------

type Props = {
  children: React.ReactNode;
};

export function AuthProvider({ children }: Props) {
  const { state, setState } = useSetState<AuthState>({
    user: null,
    loading: true,
  });

  const revision = useRef(0);
  const checkUserSession = useCallback(async () => {
    const current = ++revision.current;
    const user = AUTH.currentUser;
    delete axios.defaults.headers.common.Authorization;
    setState({ user: null, loading: true });
    if (!user || (!user.emailVerified && !user.phoneNumber)) {
      setState({ user: null, loading: false });
      return;
    }
    try {
      let session = await user.getIdTokenResult();
      // Following an email link can update the account before the cached token expires.
      if (user.emailVerified && session.claims.email_verified !== true) {
        session = await user.getIdTokenResult(true);
      }
      const email = user.emailVerified && session.claims.email_verified === true;
      const phone = session.signInProvider === 'phone' && !!user.phoneNumber &&
        session.claims.phone_number === user.phoneNumber;
      if (session.signInProvider === 'anonymous' || (!email && !phone)) {
        throw new Error('Verified contact required.');
      }
      const accessToken = session.token;
      const profile = doc(FIRESTORE, 'USER_INFO', user.uid);
      let snapshot = await getDoc(profile);
      if (phone && !snapshot.exists()) {
        if (current !== revision.current || user !== AUTH.currentUser) return;
        await httpsCallable(getFunctions(firebaseApp), 'userFunctions-initializePhoneAccount')({});
        snapshot = await getDoc(profile);
        if (!snapshot.exists()) throw new Error('Account unavailable.');
      }
      if (snapshot.data()?.userMetadata?.isDeleted === true) throw new Error('Account unavailable.');
      if (current !== revision.current || user !== AUTH.currentUser) return;
      setState({
        user: { ...user, ...snapshot.data(), uid: user.uid, accessToken },
        loading: false,
      });
      axios.defaults.headers.common.Authorization = `Bearer ${accessToken}`;
    } catch {
      if (current === revision.current) setState({ user: null, loading: false });
    }
  }, [setState]);

  useEffect(() => {
    const unsubscribe = onAuthStateChanged(AUTH, checkUserSession);
    return () => {
      revision.current += 1;
      unsubscribe();
    };
  }, [checkUserSession]);

  const checkAuthenticated = state.user ? 'authenticated' : 'unauthenticated';

  const status = state.loading ? 'loading' : checkAuthenticated;

  const memoizedValue = useMemo(
    () => ({
      user: state.user
        ? {
            ...state.user,
            id: state.user?.uid,
            accessToken: state.user?.accessToken,
            displayName: state.user?.displayName,
            photoURL: state.user?.photoURL,
          }
        : null,
      checkUserSession,
      loading: status === 'loading',
      authenticated: status === 'authenticated',
      unauthenticated: status === 'unauthenticated',
    }),
    [checkUserSession, state.user, status]
  );

  return <AuthContext.Provider value={memoizedValue}>{children}</AuthContext.Provider>;
}
