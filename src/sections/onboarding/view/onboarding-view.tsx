import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { useState } from 'react';

import { AUTH } from 'src/lib/firebase';
import { CONFIG } from 'src/config-global';
import { copy } from 'src/sections/auth/firebase/registration/copy';
import { RegistrationHeader } from 'src/sections/auth/firebase/registration/header';

import { identityCopy } from '../identity-copy';
import { openVerification, useIdentityStatus } from '../identity-status';

import 'src/sections/auth/firebase/registration/registration.css';

export function OnboardingView() {
  const uid = AUTH.currentUser?.uid;
  const { state, role } = useIdentityStatus(uid);
  const [language, setLanguage] = useState<Language>('en');
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);
  const text = identityCopy[language];
  const actionable = ['expired', 'start', 'requires_input', 'canceled', 'redacted', 'incomplete', 'underage'].includes(state);

  async function verify() {
    if (!uid || pending || !actionable) return;
    setPending(true);
    setFailed(false);
    try {
      await openVerification(uid);
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="jm-join" lang={language} dir={language === 'ar' ? 'rtl' : 'ltr'}>
      <RegistrationHeader language={language} onChange={setLanguage} />
      <div className="jm-grid">
        <section>
          <h1>{text.heading}</h1>
          <p>{text.intro}</p>
          <p>{text.privacy}</p>
        </section>
        <section className="jm-form" aria-live="polite">
          {state === 'loading' ? <p>{copy[language].busy}</p> : <h2>{text[state]}</h2>}
          {state === 'processing' && <p>{text.wait}</p>}
          {state === 'underage' && <p>{text.later}</p>}
          {actionable && (
            <button className="jm-action jm-participate" type="button" onClick={verify} disabled={pending}>
              {pending ? copy[language].busy : state === 'start' ? text.action :
                state === 'requires_input' ? text.resume : text.retry}
            </button>
          )}
          {actionable && failed && <p role="alert">{text.failed}</p>}
          {state === 'verified' && role === 'userId' && (
            <a className="jm-action jm-participate jm-continue" href={CONFIG.site.basePath + CONFIG.auth.redirectPath}>
              {text.next}
            </a>
          )}
          {role !== 'waliId' && (
            <div className="jm-sign-in">
              <a href={CONFIG.site.basePath + '/auth/firebase/participation'}>{text.settings}</a>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
