import type { ReactNode } from 'react';
import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { CONFIG } from 'src/config-global';
import { alertCopy } from 'src/notifications/copy';
import { localLink } from 'src/sections/auth/firebase/registration/access';
import { RegistrationHeader } from 'src/sections/auth/firebase/registration/header';

import { waliCopy } from './wali/copy';
import { accountCopy } from './account-copy';
import { reviewCopy } from './interview/copy';
import { proposalCopy } from './proposals/copy';
import { MatchSummaryWidget } from './match-summary-widget';

import 'src/sections/auth/firebase/registration/registration.css';
import './account-home.css';

export type Panel = 'profile' | 'introductions' | 'wali' | 'progress' | 'settings';

export type HomeProps = {
  language: Language;
  changeLanguage: (language: Language) => void;
  open: (panel: Panel, questionId?: string) => void;
  connect: () => void;
  starting: boolean;
  failed: boolean;
};

export function AccountHome({ language, changeLanguage, open, connect, starting, failed, controls }:
  HomeProps & { controls?: ReactNode }) {
  const text = accountCopy[language];
  const review = reviewCopy[language];
  const actions: [Panel, string][] = [
    ['profile', text.profile], ['introductions', proposalCopy[language].title], ['wali', waliCopy[language].title],
    ['progress', proposalCopy[language].stats], ['settings', alertCopy[language].title],
  ];
  return (
    <main className="jm-join jm-account" lang={language} dir={language === 'ar' ? 'rtl' : 'ltr'}>
      <RegistrationHeader signedIn language={language} onChange={changeLanguage} locked={starting || !!controls} />
      <div className="jm-grid">
        <section>
          <h1>{text.title}</h1>
          <p>{text.intro}</p>
          <p>{text.mic}</p>
          <div className="jm-interview">
            {controls || (
              <button type="button" className="jm-action" disabled={starting} onClick={connect}>
                {starting ? review.starting : review.start}
              </button>
            )}
          </div>
          {failed && <p role="alert">{review.failed}</p>}
        </section>
        <section>
          <h2>{text.actions}</h2>
          <nav aria-label={text.actions}>
            {actions.map(([name, label]) =>
              <button key={name} type="button" onClick={() => open(name)}>{label}</button>)}
            <a href={localLink(CONFIG.site.basePath + '/dashboard/onboarding', language)}>{text.account}</a>
          </nav>
          <MatchSummaryWidget language={language} />
        </section>
      </div>
    </main>
  );
}
