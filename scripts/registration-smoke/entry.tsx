import '../../src/auth/context/firebase/referral-entry';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { connectAuthEmulator } from 'firebase/auth';
import { connectFunctionsEmulator, getFunctions } from 'firebase/functions';
import { connectFirestoreEmulator } from 'firebase/firestore';

import { AUTH, FIRESTORE, firebaseApp } from '../../src/lib/firebase';
import { AuthProvider } from '../../src/auth/context/firebase/auth-provider';
import { FirebaseSignUpView } from '../../src/sections/auth/firebase/firebase-sign-up-view';

connectAuthEmulator(AUTH, 'http://127.0.0.1:9198', { disableWarnings: true });
connectFirestoreEmulator(FIRESTORE, '127.0.0.1', 8876);
connectFunctionsEmulator(getFunctions(firebaseApp), '127.0.0.1', Number(location.port));
createRoot(document.getElementById('root')!).render(
  <StrictMode><AuthProvider><FirebaseSignUpView /></AuthProvider></StrictMode>
);
