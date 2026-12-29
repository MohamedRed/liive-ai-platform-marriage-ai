import type { FormEvent } from 'react';

import { useState } from 'react';

import { sendPasswordResetEmail } from 'src/auth/context/firebase/action';

import { copy } from './registration/copy';
import { accessCopy } from './registration/access-copy';
import { AccessLayout, entryLanguage, SignInLink } from './registration/access';

export function FirebaseResetPasswordView() {
  const [language, setLanguage] = useState(entryLanguage);
  const [state, setState] = useState<'ready' | 'busy' | 'sent' | 'error'>('ready');
  const labels = accessCopy[language];
  const text = copy[language];
  const busy = state === 'busy';

  async function request(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const email = String(new FormData(event.currentTarget).get('email')).trim();
    setState('busy');
    try {
      await sendPasswordResetEmail({ email });
      setState('sent');
    } catch (error) {
      const code = (error as { code?: string })?.code;
      setState(code === 'auth/user-not-found' || code === 'auth/user-disabled' ? 'sent' : 'error');
    }
  }

  return (
    <AccessLayout language={language} onChange={setLanguage} heading={labels.reset} intro={labels.explain}>
      {state === 'sent' ? (
        <div role="status">
          <h2>{text.check}</h2>
          <p>{labels.sent}</p>
        </div>
      ) : (
        <form aria-busy={busy} onSubmit={request}>
          {state === 'error' && <p role="alert">{labels.retry}</p>}
          <fieldset disabled={busy}>
            <label>{text.email}<input name="email" type="email" dir="ltr" autoComplete="email" required /></label>
            <button className="jm-action" type="submit">{busy ? text.busy : labels.request}</button>
          </fieldset>
        </form>
      )}
      <SignInLink language={language} label={labels.back} />
    </AccessLayout>
  );
}
