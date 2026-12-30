import type { User } from 'firebase/auth';

import {
  signOut as _signOut,
  signInWithPopup as _signInWithPopup,
  GithubAuthProvider as _GithubAuthProvider,
  GoogleAuthProvider as _GoogleAuthProvider,
  TwitterAuthProvider as _TwitterAuthProvider,
  sendPasswordResetEmail as _sendPasswordResetEmail,
  signInWithEmailAndPassword as _signInWithEmailAndPassword,
} from 'firebase/auth';

import {AUTH} from 'src/lib/firebase';

// ----------------------------------------------------------------------

export type SignInParams = {
  email: string;
  password: string;
};

export type ForgotPasswordParams = {
  email: string;
};

/** **************************************
 * Sign in
 *************************************** */
export async function requireVerifiedSignIn(user: User) {
  if (AUTH.currentUser !== user) throw new Error('Account changed.');
  if (!user.emailVerified) {
    await _signOut(AUTH);
    throw new Error('Verified email required.');
  }
}

export const signInWithPassword = async ({ email, password }: SignInParams): Promise<void> => {
  const { user } = await _signInWithEmailAndPassword(AUTH, email, password);
  await requireVerifiedSignIn(user);
};

export const signInWithGoogle = async () => {
  const provider = new _GoogleAuthProvider();
  return _signInWithPopup(AUTH, provider);
};

export const signInWithGithub = async () => {
  const provider = new _GithubAuthProvider();
  return _signInWithPopup(AUTH, provider);
};

export const signInWithTwitter = async () => {
  const provider = new _TwitterAuthProvider();
  return _signInWithPopup(AUTH, provider);
};

/** **************************************
 * Sign out
 *************************************** */
export const signOut = async (): Promise<void> => {
  await _signOut(AUTH);
};

/** **************************************
 * Reset password
 *************************************** */
export const sendPasswordResetEmail = async ({ email }: ForgotPasswordParams): Promise<void> => {
  await _sendPasswordResetEmail(AUTH, email);
};
