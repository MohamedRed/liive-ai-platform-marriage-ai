import type { FormEvent } from 'react';

import { useState } from 'react';

import { CONFIG } from 'src/config-global';
import { paths } from 'src/routes/paths';
import { useAuthContext } from 'src/auth/hooks/use-auth-context';
import {
  requireVerifiedSignIn, signInWithGoogle, signInWithGithub, signInWithTwitter, signInWithPassword,
} from 'src/auth/context/firebase/action';

import { copy } from './registration/copy';
import { accessCopy } from './registration/access-copy';
import { phoneEnabled } from './registration/phone';
import { phoneCopy } from './registration/phone-copy';
import { AccessLayout, entryLanguage, localLink, PasswordField } from './registration/access';

const providers = { Google: signInWithGoogle, GitHub: signInWithGithub, Twitter: signInWithTwitter };

export function FirebaseSignInView() {
  const { checkUserSession } = useAuthContext();
  const [language, setLanguage] = useState(entryLanguage);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const text = copy[language];
  const labels = accessCopy[language];
  const link = (path: string) => localLink(CONFIG.site.basePath + path, language);

  async function submit(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError(false);
    try {
      await action();
      await checkUserSession?.();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const email = String(data.get('email')).trim();
    const password = String(data.get('password'));
    void submit(() => signInWithPassword({ email, password }));
  }

  return (
    <AccessLayout language={language} onChange={setLanguage} heading={labels.welcome} intro={labels.intro}>
      <h2>{text.signIn}</h2>
      {error && <p role="alert">{labels.error}</p>}
      <form onSubmit={signIn} aria-busy={busy}>
        <fieldset disabled={busy}>
          <label>{text.email}<input name="email" type="email" autoComplete="username" dir="ltr" required /></label>
          <PasswordField language={language} />
          <a className="jm-reset" href={link(paths.auth.firebase.resetPassword)}>{labels.forgot}</a>
          <button className="jm-action" type="submit">{busy ? text.busy : text.signIn}</button>
          {phoneEnabled && <a className="jm-phone-link" href={link(paths.auth.firebase.signUp + '?method=phone')}>
            {phoneCopy[language].title}
          </a>}
          <div className="jm-social">
            <span>{text.alternate}</span>
            {Object.entries(providers).map(([name, login]) => (
              <button type="button" key={name} onClick={() => submit(async () => {
                const { user } = await login();
                await requireVerifiedSignIn(user);
              })}>{name}</button>
            ))}
          </div>
        </fieldset>
      </form>
      <div className="jm-sign-in">{labels.new} <a href={link(paths.auth.firebase.signUp)}>{text.title}</a></div>
    </AccessLayout>
  );
}
