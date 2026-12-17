import { doc, getDoc } from 'firebase/firestore';
import { onAuthStateChanged } from 'firebase/auth';
import { useRef, useMemo, useEffect, useCallback } from 'react';

import { useSetState } from 'src/hooks/use-set-state';

import axios from 'src/utils/axios';

import { AUTH, FIRESTORE } from 'src/lib/firebase';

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
    if (!user?.emailVerified) {
      setState({ user: null, loading: false });
      return;
    }
    try {
      const [snapshot, accessToken] = await Promise.all([
        getDoc(doc(FIRESTORE, 'USER_INFO', user.uid)), user.getIdToken(),
      ]);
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
