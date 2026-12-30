import type { UserCredential } from 'firebase/auth';

import { getFunctions, httpsCallable } from 'firebase/functions';
import { getAdditionalUserInfo, sendEmailVerification, createUserWithEmailAndPassword } from 'firebase/auth';

import { AUTH, firebaseApp } from 'src/lib/firebase';

type SignUpParams = { email: string; password: string; firstName: string; lastName: string };

export async function recordSignup(credential: UserCredential, code?: string) {
  if (!code || !getAdditionalUserInfo(credential)?.isNewUser ||
      AUTH.currentUser?.uid !== credential.user.uid) return;
  try {
    const record = httpsCallable(getFunctions(firebaseApp), 'userFunctions-recordReferral', { timeout: 5000 });
    await record({ code, consent: true });
  } catch {
    // Attribution is optional. Never retry it against a different account or log the token.
    console.warn('Signup attribution was not confirmed.');
  }
}

export async function finishSocialSignup(credential: UserCredential, code?: string) {
  await recordSignup(credential, code);
  if (!credential.user.emailVerified) await sendEmailVerification(credential.user);
  return credential.user.emailVerified;
}

export async function startEmailSignup(
  { email, password, firstName, lastName }: SignUpParams,
  code?: string
) {
  const credential = await createUserWithEmailAndPassword(AUTH, email, password);
  // Retrying profile setup or email delivery must never create a second account.
  return async () => {
    if (AUTH.currentUser?.uid !== credential.user.uid) throw new Error('Session changed.');
    const update = httpsCallable(getFunctions(firebaseApp), 'userFunctions-updateUserProfile');
    await update({ name: { firstName, lastName }, displayName: firstName + ' ' + lastName });
    await sendEmailVerification(credential.user);
    await recordSignup(credential, code);
  };
}
