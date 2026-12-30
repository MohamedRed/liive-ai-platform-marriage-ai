import type { Language } from './copy';

import { useEffect, useState } from 'react';
import { doc, onSnapshot } from 'firebase/firestore';
import { getFunctions, httpsCallable } from 'firebase/functions';

import { entryLanguage, localLink } from 'src/sections/auth/firebase/registration/access';
import { CONFIG } from 'src/config-global';
import { AUTH, FIRESTORE, firebaseApp } from 'src/lib/firebase';

import { copy } from './copy';
import { RegistrationHeader } from './header';
import { PartnerPreferences, type Preferences } from './partner-preferences';
import { networkCopy } from './network-copy';

import './registration.css';

const consentVersion = 'unified-network-v1';

export default function Participation() {
  const [language, setLanguage] = useState<Language>(entryLanguage);
  const [profile, setProfile] = useState<{ uid: string; revision: string | null; preferences?: Preferences }>();
  const [enabled, setEnabled] = useState<boolean>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<'load' | 'save'>();
  const uid = AUTH.currentUser?.uid;
  const text = networkCopy[language];

  useEffect(() => {
    setEnabled(undefined);
    setProfile(undefined);
    if (!uid) return undefined;
    const unavailable = () => { setEnabled(undefined); setError('load'); };
    return onSnapshot(doc(FIRESTORE, 'USER_INFO', uid), { includeMetadataChanges: true }, (snap) => {
      if (snap.metadata.fromCache) return;
      if (!snap.exists()) { unavailable(); return; }
      const choice = snap.get('matching');
      setProfile({ uid, revision: choice?.revision ?? null, preferences: snap.get('preferences') });
      setEnabled(choice?.enabled === true && choice.consentVersion === consentVersion);
      setError(undefined);
    }, unavailable);
  }, [uid]);

  async function changeChoice() {
    if (enabled === undefined || pending || !uid || profile?.uid !== uid || AUTH.currentUser?.uid !== uid) return;
    setPending(true);
    setError(undefined);
    try {
      const change = httpsCallable<unknown, { enabled: boolean }>(
        getFunctions(firebaseApp), 'userFunctions-setNetworkParticipation'
      );
      await change(enabled ? { enabled: false } : {
        enabled: true, consentVersion, expectedRevision: profile.revision,
      });
    } catch {
      setError('save');
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="jm-join" lang={language} dir={language === 'ar' ? 'rtl' : 'ltr'}>
      <RegistrationHeader signedIn language={language} onChange={setLanguage} />
      <div className="jm-grid jm-choices">
        <section>
          <h1>{text.heading}</h1>
          <p>{text.intro}</p>
          <p>{text.detail}</p>
        </section>
        <section className="jm-form" aria-live="polite">
          {enabled !== undefined && profile?.uid === uid && uid && (
            <>
              <h2>{enabled ? text.enabled : text.disabled}</h2>
              <button className="jm-action jm-participate" type="button" onClick={changeChoice} disabled={pending}>
                {pending ? copy[language].busy : enabled ? text.leave : text.join}
              </button>
              <PartnerPreferences key={uid} uid={uid} language={language} initial={profile?.preferences} />
            </>
          )}
          {enabled === undefined && !error && <p>{copy[language].busy}</p>}
          {error && <p role="alert">{error === 'load' ? text.unavailable : copy[language].error}</p>}
          <div className="jm-sign-in"><a href={localLink(CONFIG.site.basePath + CONFIG.auth.redirectPath, language)}>{text.home}</a></div>
        </section>
      </div>
    </main>
  );
}
