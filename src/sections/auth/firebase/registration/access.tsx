import type { ReactNode } from 'react';
import type { Language } from './copy';

import { useState } from 'react';

import { CONFIG } from 'src/config-global';
import { paths } from 'src/routes/paths';

import { copy, languages } from './copy';
import { RegistrationHeader } from './header';

import './registration.css';

export function entryLanguage(): Language {
  const lang = new URLSearchParams(window.location.search).get('lang');
  return lang && Object.prototype.hasOwnProperty.call(languages, lang) ? lang as Language : 'en';
}

export function localLink(path: string, language: Language) {
  return language === 'en' ? path : path + (path.includes('?') ? '&' : '?') + 'lang=' + language;
}

export function AccessLayout({ language, onChange, heading, intro, children }: {
  language: Language;
  onChange: (next: Language) => void;
  heading: string;
  intro: string;
  children: ReactNode;
}) {
  return (
    <main className="jm-join jm-access" lang={language} dir={language === 'ar' ? 'rtl' : 'ltr'}>
      <RegistrationHeader language={language} onChange={onChange} />
      <div className="jm-grid">
        <section>
          <h1>{heading}</h1>
          <p>{intro}</p>
        </section>
        <section className="jm-form" aria-live="polite">
          {children}
        </section>
      </div>
    </main>
  );
}

export function SignInLink({ language, label }: { language: Language; label: string }) {
  return (
    <div className="jm-sign-in">
      <a href={localLink(CONFIG.site.basePath + paths.auth.firebase.signIn, language)}>{label}</a>
    </div>
  );
}

export function PasswordField({ language, create = false }: { language: Language; create?: boolean }) {
  const [show, setShow] = useState(false);
  const text = copy[language];
  return (
    <div>
      <label htmlFor="jm-password">{text.password}</label>
      <div className="jm-password">
        <input id="jm-password" name="password" type={show ? 'text' : 'password'}
          placeholder={create ? text.minimum : undefined}
          autoComplete={create ? 'new-password' : 'current-password'} minLength={6} required />
        <button type="button" aria-controls="jm-password" aria-pressed={show} onClick={() => setShow(!show)}>
          {show ? text.hide : text.show}
        </button>
      </div>
    </div>
  );
}
