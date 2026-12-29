import type { Language } from './copy';

import { useState } from 'react';
import { signOut } from 'src/auth/context/firebase/action';

import { selectLanguage } from './language';
import { copy, languages } from './copy';

const exit = { en: 'Sign out', sv: 'Logga ut', fr: 'Déconnexion', ar: 'تسجيل الخروج' };

export function RegistrationHeader({ language, onChange, signedIn, locked }: {
  signedIn?: boolean;
  locked?: boolean;
  language: Language;
  onChange: (next: Language) => void;
}) {
  const [status, setStatus] = useState<'pending' | 'failed'>();
  async function leave() {
    setStatus('pending');
    try {
      await signOut();
    } catch {
      setStatus('failed');
    }
  }
  return (
    <header>
      <span dir="ltr">Just Married</span>
      {signedIn && <button className="jm-exit" type="button" disabled={status === 'pending'} onClick={leave}>
        {exit[language]}
      </button>}
      <select disabled={locked} value={language} aria-label={copy[language].language}
        onChange={event => {
          const next = event.target.value as Language;
          selectLanguage(next);
          onChange(next);
        }}>
        {Object.entries(languages).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select>
      {status === 'failed' && <p role="alert">{copy[language].error}</p>}
    </header>
  );
}
