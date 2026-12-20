import {
  getAuth,
  PhoneAuthProvider,
  type ApplicationVerifier,
  signOut as _signOut,
  signInWithPopup as _signInWithPopup,
  GithubAuthProvider as _GithubAuthProvider,
  GoogleAuthProvider as _GoogleAuthProvider,
  TwitterAuthProvider as _TwitterAuthProvider,
  signInWithCredential as _signInWithCredential,
  signInWithPhoneNumber as _signInWithPhoneNumber,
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

export type PhoneSignInParams = {
  phoneNumber: string;
  appVerifier: ApplicationVerifier;
};

/** **************************************
 * Sign in
 *************************************** */
export const signInWithPassword = async ({ email, password }: SignInParams): Promise<void> => {
  try {
    await _signInWithEmailAndPassword(AUTH, email, password);

    const user = AUTH.currentUser;

    if (!user?.emailVerified) {
      throw new Error('Email not verified!');
    }
  } catch (error) {
    console.error('Error during sign in with password:', error);
    throw error;
  }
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

export const signInWithPhoneNumber = async ({
  phoneNumber,
  appVerifier,
}: PhoneSignInParams): Promise<string> => {
  const auth = getAuth();

  try {
    // Request SMS code
    const confirmationResult = await _signInWithPhoneNumber(auth, phoneNumber, appVerifier);

    // Return the verification ID for later use
    return confirmationResult.verificationId;
  } catch (error) {
    console.error("Error during phone sign-in:", error);
    throw error;
  }
};

export const verifyPhoneNumber = async (verificationId: string, verificationCode: string): Promise<void> => {
  const auth = getAuth();

  try {
    const credential = PhoneAuthProvider.credential(verificationId, verificationCode);
    await _signInWithCredential(auth, credential);
  } catch (error) {
    console.error("Error during phone number verification:", error);
    throw error;
  }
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
