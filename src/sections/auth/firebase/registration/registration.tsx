import type { FormEvent } from 'react';
import type { Language } from './copy';

import { useRef, useState } from 'react';

import { copy } from './copy';
import { PhoneRegistration, phoneEnabled } from './phone';
import { phoneCopy } from './phone-copy';
import { RegistrationHeader } from './header';

import './registration.css';

type Fields = { firstName: string; lastName: string; email: string; password: string };
type Finish = () => Promise<void>;
const providers = ['Google', 'GitHub', 'Twitter'] as const;
type Props = {
  referral?: string;
  signInPath: string;
  startEmail: (fields: Fields, code?: string) => Promise<Finish>;
  startSocial: (provider: typeof providers[number], code?: string) => Promise<boolean>;
};

export function Registration({ referral, signInPath, startEmail, startSocial }: Props) {
  const [language, setLanguage] = useState<Language>('en');
  const [count, setCount] = useState(false);
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [phone, setPhone] = useState(() => phoneEnabled && new URLSearchParams(window.location.search).get('method') === 'phone');
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<'error' | 'invalid' | 'pending' | 'used'>();
  const pending = useRef<Finish>();
  const text = copy[language];
  const code = count ? referral : undefined;

  async function submit(action: () => Promise<void>) {
    if (busy) return;
    setError(undefined);
    setBusy(true);
    try {
      await action();
    } catch (err) {
      if (pending.current) setError('pending');
      else if ((err as { code?: string })?.code === 'auth/email-already-in-use') setError('used');
      else setError('error');
    } finally {
      setBusy(false);
    }
  }

  async function finish() {
    if (!pending.current) return;
    await pending.current();
    pending.current = undefined;
    setSent(true);
  }

  function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const fields = {
      firstName: String(form.get('firstName')).trim(), lastName: String(form.get('lastName')).trim(),
      email: String(form.get('email')).trim(), password: String(form.get('password')),
    };
    if (!fields.firstName || !fields.lastName) {
      setError('invalid');
      return;
    }
    void submit(async () => {
      pending.current = await startEmail(fields, code);
      await finish();
    });
  }

  return (
    <main className="jm-join" lang={language} dir={language === 'ar' ? 'rtl' : 'ltr'}>
      <RegistrationHeader language={language} onChange={setLanguage} />
      <div className="jm-grid">
        <section>
          <h1>{text.heading}</h1>
          <p>{text.intro}</p>
          {referral && <p>{text.privacy}</p>}
        </section>
        <section className="jm-form" aria-busy={busy}>
          <h2 aria-live="polite">{phone ? phoneCopy[language].title : sent ? text.check : text.title}</h2>
          {sent && <p>{text.sent}</p>}
          {error && <p role="alert">{text[error]}</p>}
          {phone ? (
            <PhoneRegistration language={language} referral={referral} onEmail={() => setPhone(false)} />
          ) : error === 'pending' || pending.current ? (
            <button className="jm-action" type="button" disabled={busy} onClick={() => submit(finish)}>
              {busy ? text.busy : text.retry}
            </button>
          ) : !sent && (
            <form onSubmit={register}>
              <fieldset disabled={busy}>
                <div className="jm-names">
                  <label>{text.first}<input name="firstName" autoComplete="given-name" maxLength={80} required /></label>
                  <label>{text.last}<input name="lastName" autoComplete="family-name" maxLength={80} required /></label>
                </div>
                <label>{text.email}<input name="email" type="email" autoComplete="email" dir="ltr" required /></label>
                <div>
                  <label htmlFor="jm-password">{text.password}</label>
                  <div className="jm-password">
                    <input id="jm-password" name="password" type={show ? 'text' : 'password'}
                      placeholder={text.minimum} autoComplete="new-password" minLength={6} required />
                    <button type="button" onClick={() => setShow(!show)}>{show ? text.hide : text.show}</button>
                  </div>
                </div>
                {referral && (
                  <label className="jm-consent">
                    <input type="checkbox" checked={count} onChange={(event) => setCount(event.target.checked)} />
                    {text.consent}
                  </label>
                )}
                <button className="jm-action" type="submit">{busy ? text.busy : text.create}</button>
                {phoneEnabled &&
                  <button type="button" onClick={() => { setError(undefined); setPhone(true); }}>
                    {phoneCopy[language].title}
                  </button>}
                <div className="jm-social">
                  <span>{text.alternate}</span>
                  {providers.map((provider) => (
                    <button key={provider} type="button" onClick={() => submit(async () => {
                      const verified = await startSocial(provider, code);
                      if (!verified) setSent(true);
                    })}>{provider}</button>
                  ))}
                </div>
                <small>{text.terms}</small>
              </fieldset>
            </form>
          )}
          <div className="jm-sign-in">{!sent && text.existing} <a href={signInPath}>{text.signIn}</a></div>
        </section>
      </div>
    </main>
  );
}
