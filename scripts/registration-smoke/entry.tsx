import '../../src/auth/context/firebase/referral-entry';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { InterviewHarness } from './interview';
import { OnboardingGuard } from '../../src/auth/guard/onboarding-guard';
import { OnboardingView } from '../../src/sections/onboarding/view/onboarding-view';
import { AccountHome } from '../../src/sections/assistant/account-home';
import { UserProfile } from '../../src/sections/assistant/user-profile';
import { entryLanguage } from '../../src/sections/auth/firebase/registration/access';
import { StrictMode, useContext, useState } from 'react';
import { AuthContext } from '../../src/auth/context/auth-context';
import Participation from '../../src/sections/auth/firebase/registration/participation';
import { createRoot } from 'react-dom/client';
import { UserSettings } from '../../src/sections/assistant/user-settings';
import { ChatVideo } from '../../src/sections/assistant/chat-video';
import { MatchMaking } from '../../src/sections/assistant/match-making';
import { UserStatistics } from '../../src/sections/assistant/user-statistics';
import { connectAuthEmulator, signInWithEmailAndPassword } from 'firebase/auth';
import { connectFunctionsEmulator, getFunctions, httpsCallable } from 'firebase/functions';
import { connectFirestoreEmulator } from 'firebase/firestore';

import { AUTH, FIRESTORE, firebaseApp } from '../../src/lib/firebase';
import { AuthProvider } from '../../src/auth/context/firebase/auth-provider';
import { FirebaseSignInView } from '../../src/sections/auth/firebase/firebase-sign-in-view';
import { FirebaseResetPasswordView } from '../../src/sections/auth/firebase/firebase-reset-password-view';
import { FirebaseVerifyView } from '../../src/sections/auth/firebase/firebase-verify-view';
import { FirebaseSignUpView } from '../../src/sections/auth/firebase/firebase-sign-up-view';

connectAuthEmulator(AUTH, 'http://127.0.0.1:9198', { disableWarnings: true });
if (AUTH.emulatorConfig?.host !== '127.0.0.1' || AUTH.emulatorConfig.port !== 9198) throw Error('Local auth required');
AUTH.settings.appVerificationDisabledForTesting = true;
connectFirestoreEmulator(FIRESTORE, '127.0.0.1', 8876);
connectFunctionsEmulator(getFunctions(firebaseApp), '127.0.0.1', Number(location.port));
// Only the test bundle exposes this in-memory room. No call or microphone is opened.
Object.assign(window, {
  hasSignedInAccount: () => AUTH.currentUser !== null,
  async signInFixture(email: string, password: string) {
    await signInWithEmailAndPassword(AUTH, email, password);
  },
  async readReviewFixture() {
    try {
      const read = httpsCallable(getFunctions(firebaseApp), 'marriageFunctions-getReviewableAnswers');
      return (await read({})).data;
    } catch {
      return 'denied';
    }
  },
});

function AccountHarness() {
  const [language, changeLanguage] = useState(entryLanguage);
  const [profile, setProfile] = useState(false);
  return <>
    <AccountHome language={language} changeLanguage={changeLanguage} open={panel => setProfile(panel === 'profile')}
      connect={() => { throw Error('No call in account tests'); }} starting={false} failed={false} />
    <UserProfile isOpen={profile} onClose={() => setProfile(false)} language={language} />
  </>;
}

function SmokeRoute() {
  const session = useContext(AuthContext);
  if (location.pathname.endsWith('/reset-password')) return <FirebaseResetPasswordView />;
  if (location.pathname.endsWith('/verify')) return <FirebaseVerifyView />;
  if (location.pathname.endsWith('/sign-in')) {
    return session?.authenticated ? <OnboardingView /> : <FirebaseSignInView />;
  }
  if (new URLSearchParams(location.search).get('method') === 'phone' && session?.authenticated) {
    return <OnboardingView />;
  }
  if (location.pathname === '/alerts') {
    return session?.authenticated ? <UserSettings isOpen onClose={() => history.back()} /> : null;
  }
  if (location.pathname === '/video') {
    if (!session?.authenticated || !AUTH.currentUser) return null;
    return <ChatVideo request={{
      uid: AUTH.currentUser.uid, wali: false, revision: 'a'.repeat(64),
      language: location.search === '?ar' ? 'ar' : 'en',
    }} onClose={() => history.back()} />;
  }
  if (location.pathname === '/proposals' || location.pathname === '/progress') {
    if (!session?.authenticated) return null;
    const Panel = location.pathname === '/progress' ? UserStatistics : MatchMaking;
    return <Panel isOpen onClose={() => history.back()} />;
  }
  if (location.pathname.startsWith('/dashboard/')) {
    return session?.authenticated ? (
      <BrowserRouter>
        <Routes>
          <Route path="/dashboard/home" element={
            <OnboardingGuard pending={null}><AccountHarness /></OnboardingGuard>
          } />
          <Route path="/dashboard/onboarding" element={<OnboardingView />} />
          <Route path="/dashboard/assistant" element={
            <OnboardingGuard pending={null}><div>Protected account</div><InterviewHarness /></OnboardingGuard>
          } />
        </Routes>
      </BrowserRouter>
    ) : null;
  }
  if (location.pathname.endsWith('/participation')) return session?.authenticated ? <Participation /> : null;
  return <FirebaseSignUpView />;
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><AuthProvider><SmokeRoute /></AuthProvider></StrictMode>
);
