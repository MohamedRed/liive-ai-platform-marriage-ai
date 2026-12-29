import { doc, getDocFromServer } from 'firebase/firestore';

import { AUTH, FIRESTORE } from 'src/lib/firebase';

type Agent = { identity: string; isAgent: boolean };
type VerificationRoom = {
  localParticipant: { identity: string };
  registerRpcMethod: (method: string, handler: (request: { callerIdentity: string }) => Promise<string>) => void;
  unregisterRpcMethod: (method: string) => void;
};

// This answer is for conversation only. The matching worker independently
// verifies eligibility against the private records before publishing a result.
export function registerVoiceIdentity(room: VerificationRoom, agent?: Agent) {
  let active = true;
  room.registerRpcMethod('verify_identity', async ({ callerIdentity }) => {
    const user = AUTH.currentUser;
    if (!active || !user || user.uid !== room.localParticipant.identity ||
        !agent?.isAgent || !agent.identity || callerIdentity !== agent.identity) return 'false';
    try {
      const status = await getDocFromServer(doc(FIRESTORE, 'IDENTITY_STATUS', user.uid));
      return String(active && user === AUTH.currentUser && user.uid === room.localParticipant.identity &&
        Number.isSafeInteger(status.get('validUntil')) && status.get('validUntil') > Date.now() &&
        !status.metadata.hasPendingWrites && status.get('role') === 'userId' && status.get('status') === 'verified');
    } catch {
      return 'false';
    }
  });
  return () => {
    active = false;
    room.unregisterRpcMethod('verify_identity');
  };
}
