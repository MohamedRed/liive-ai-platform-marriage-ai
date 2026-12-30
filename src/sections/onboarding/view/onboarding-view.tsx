import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { useState } from 'react';

import { AUTH } from 'src/lib/firebase';
import { entryLanguage, localLink } from 'src/sections/auth/firebase/registration/access';
import { CONFIG } from 'src/config-global';
import { copy } from 'src/sections/auth/firebase/registration/copy';
import { RegistrationHeader } from 'src/sections/auth/firebase/registration/header';

import { UserSettings } from 'src/sections/assistant/user-settings';
import { alertCopy } from 'src/notifications/copy';
import { WaliCreateView } from 'src/sections/assistant/wali-create-view';
import { waliCopy } from 'src/sections/assistant/wali/copy';
import { MatchMaking, type VideoRequest } from 'src/sections/assistant/match-making';
import { ChatVideo } from 'src/sections/assistant/chat-video';
import { proposalCopy } from 'src/sections/assistant/proposals/copy';

import { AccountRemoval } from '../account-removal';
import { identityCopy } from '../identity-copy';
import { openVerification, useIdentityStatus } from '../identity-status';

import 'src/sections/auth/firebase/registration/registration.css';

export function OnboardingView() {
  const uid = AUTH.currentUser?.uid;
  const { state, role } = useIdentityStatus(uid);
  const [language, setLanguage] = useState<Language>(entryLanguage);
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);
  const [showWali, setShowWali] = useState(false);
  const [settings, setSettings] = useState(false);
  const [reviews, setReviews] = useState(false);
  const [video, setVideo] = useState<VideoRequest>();
  const isWali = role === 'waliId';
  const canReview = isWali && state === 'verified';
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
    <>
    <main className="jm-join" lang={language} dir={language === 'ar' ? 'rtl' : 'ltr'}>
      <RegistrationHeader signedIn language={language} onChange={setLanguage} />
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
            <a className="jm-action jm-participate jm-continue" href={localLink(CONFIG.site.basePath + CONFIG.auth.redirectPath, language)}>
              {text.next}
            </a>
          )}
          {canReview && (
            <button className="jm-action jm-participate" onClick={() => setReviews(true)}>
              {proposalCopy[language].title}
            </button>
          )}
          {state !== 'loading' && state !== 'error' && (
            <div className="jm-sign-in">
              <button type="button" disabled={pending} onClick={() => setShowWali(true)}>
                {state === 'start' && !isWali ? waliCopy[language].join : waliCopy[language].title}
              </button>
            </div>
          )}
          {canReview && (
            <div className="jm-sign-in">
              <button type="button" onClick={() => setSettings(true)}>{alertCopy[language].alerts}</button>
            </div>
          )}
          {!isWali && (
            <div className="jm-sign-in">
              <a href={localLink(CONFIG.site.basePath + '/auth/firebase/participation', language)}>{text.settings}</a>
            </div>
          )}
          {uid && !pending && <AccountRemoval key={uid} uid={uid} language={language} />}
        </section>
      </div>
    </main>
    {canReview && <UserSettings wali initialLanguage={language} isOpen={settings} onClose={() => setSettings(false)} />}
    <WaliCreateView isOpen={showWali} onClose={() => setShowWali(false)} language={language} />
    {canReview && <MatchMaking isOpen={reviews} initialLanguage={language} onClose={() => setReviews(false)}
      onVideo={import.meta.env.VITE_JM_SUPERVISED_VIDEO !== 'sandbox' ? undefined : request => {
        setReviews(false);
        setVideo(request);
      }} />}
    {canReview && video && <ChatVideo request={video} onClose={() => setVideo(undefined)} />}
    </>
  );
}
