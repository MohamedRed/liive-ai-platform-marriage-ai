import { useEffect, useState } from 'react';
import { onAuthStateChanged } from 'firebase/auth';
import { getFunctions, httpsCallable } from 'firebase/functions';

import { AUTH, firebaseApp } from 'src/lib/firebase';

export type Proposal = {
  id: string;
  revision: string;
  compatibility: number | null;
  accepted: boolean;
  introduced: boolean;
};
export type Review = { userId: string; matchedUserId: string; revision: string; approved: boolean; introduced: boolean };
type Summary = { answered: number; proposals: number; compatibility: number | null };

type Queries = {
  getMatchSummary: Summary;
  getMatchOverview: Proposal[];
  getWaliReviews: Review[];
};

export function percentage(score: number, language: string) {
  return new Intl.NumberFormat(language, { style: 'percent', maximumFractionDigits: 1 }).format(score / 100);
}

const refresh = 'jm:proposals-changed';

export function refreshProposals(uid: string) {
  if (AUTH.currentUser?.uid === uid) window.dispatchEvent(new Event(refresh));
}

export function useProposals<K extends keyof Queries>(name: K) {
  const [state, setState] = useState<{ uid?: string; data?: Queries[K]; failed?: boolean }>({});
  const [version, update] = useState(0);
  const reload = () => update(value => value + 1);
  useEffect(() => {
    let generation = 0;
    const load = async () => {
      const uid = AUTH.currentUser?.uid;
      const attempt = ++generation;
      setState({ uid });
      if (!uid || document.hidden) return;
      try {
        const call = httpsCallable<Record<string, never>, Queries[K]>(getFunctions(firebaseApp), 'marriageFunctions-' + name);
        const result = await call({});
        if (attempt === generation && AUTH.currentUser?.uid === uid) setState({ uid, data: result.data });
      } catch {
        if (attempt === generation) setState({ uid, failed: true });
      }
    };
    const stop = onAuthStateChanged(AUTH, load);
    document.addEventListener('visibilitychange', load);
    window.addEventListener(refresh, load);
    window.addEventListener('focus', load);
    return () => {
      generation += 1;
      stop();
      document.removeEventListener('visibilitychange', load);
      window.removeEventListener(refresh, load);
      window.removeEventListener('focus', load);
    };
  }, [name, version]);
  return { ...(state.uid === AUTH.currentUser?.uid ? state : {}), reload };
}

export type Action = 'accept' | 'end' | 'block' | 'report';

export async function decide(uid: string, row: Proposal | Review, action: Action) {
  if (AUTH.currentUser?.uid !== uid) throw new Error('Session changed');
  if (action === 'block' || action === 'report') {
    if ('userId' in row) throw new Error('Participant required');
    const name = action === 'report' ? 'blockAndReportMarriageUser' : 'blockMarriageUser';
    const status = action === 'report' ? 'blocked_and_reported' : 'blocked';
    const call = httpsCallable<{ targetUserId: string }, { status: string; targetUserId: string }>(
      getFunctions(firebaseApp), 'marriageFunctions-' + name,
    );
    const result = await call({ targetUserId: row.id });
    if (result.data.status !== status || result.data.targetUserId !== row.id) throw new Error('Unverified receipt');
  } else {
    await recordDecision(row, action === 'accept');
  }
  refreshProposals(uid);
}

async function recordDecision(row: Proposal | Review, positive: boolean) {
  const name = 'userId' in row ? 'reviewIntroduction'
    : positive ? 'acceptMatch' : row.accepted ? 'unmatch' : 'declineMatch';
  const data = 'userId' in row
    ? { userId: row.userId, matchedUserId: row.matchedUserId, approve: positive }
    : { matchedUserId: row.id };
  await httpsCallable(getFunctions(firebaseApp), 'marriageFunctions-' + name)({ ...data, revision: row.revision });
}
