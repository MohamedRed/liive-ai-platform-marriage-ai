import type { FormEvent } from 'react';
import type { ConfirmationResult } from 'firebase/auth';
import type { Language } from './copy';

import { useEffect, useRef, useState } from 'react';
import { RecaptchaVerifier, signInWithPhoneNumber } from 'firebase/auth';

import { AUTH } from 'src/lib/firebase';
import { recordSignup } from 'src/auth/context/firebase/registration';

import { copy } from './copy';
import { phoneCopy } from './phone-copy';

export const phoneEnabled = import.meta.env.VITE_JM_PHONE_AUTH === 'sandbox';

type Props = { language: Language; referral?: string; onEmail: () => void };

export function PhoneRegistration({ language, referral, onEmail }: Props) {
  const captcha = useRef<HTMLDivElement>(null);
  const verifier = useRef<RecaptchaVerifier>();
  const challenge = useRef<ConfirmationResult>();
  const locked = useRef(false);
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [count, setCount] = useState(false);
  const text = phoneCopy[language];

  function clear() {
    verifier.current?.clear();
    verifier.current = undefined;
    captcha.current?.replaceChildren();
  }

  useEffect(() => () => {
    challenge.current = undefined;
    clear();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!phoneEnabled || locked.current) return;
    locked.current = true;
    setBusy(true);
    setError(false);
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      if (!sent) {
        const number = String(data.get('number')).replace(/[\s()-]/g, '');
        if (!/^\+[1-9]\d{7,14}$/.test(number) || !captcha.current) throw Error();
        const guard = new RecaptchaVerifier(AUTH, captcha.current, { size: 'invisible' });
        verifier.current = guard;
        const confirmation = await signInWithPhoneNumber(AUTH, number, guard);
        if (verifier.current !== guard) return;
        challenge.current = confirmation;
        clear();
        form.reset();
        setSent(true);
      } else {
        const code = String(data.get('verification'));
        if (!challenge.current || !/^\d{6}$/.test(code)) throw Error();
        form.reset();
        const credential = await challenge.current.confirm(code);
        challenge.current = undefined;
        await recordSignup(credential, count ? referral : undefined);
      }
    } catch {
      clear();
      setError(true);
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }

  return (
    <>
      {error && <p role="alert">{sent ? text.invalid : text.error}</p>}
      <form onSubmit={submit} aria-busy={busy}>
        <fieldset disabled={busy}>
          {sent ? (
            <label key="verification">{text.code}
              <input name="verification" inputMode="numeric" dir="ltr" pattern="[0-9]{6}" maxLength={6}
                autoComplete="one-time-code" required />
            </label>
          ) : (
            <>
              <label key="number">{text.number}
                <input name="number" type="tel" autoComplete="tel" placeholder="+46" maxLength={24} dir="ltr" required />
              </label>
              <small>{text.notice}</small>
              {referral && <label className="jm-consent">
                <input type="checkbox" checked={count} onChange={event => setCount(event.target.checked)} />
                {copy[language].consent}
              </label>}
            </>
          )}
          <button className="jm-action" type="submit">
            {busy ? copy[language].busy : sent ? text.verify : text.request}
          </button>
          {sent ? <button type="button" onClick={() => {
            challenge.current = undefined;
            setError(false);
            setSent(false);
          }}>{text.change}</button> : <button type="button" onClick={onEmail}>{text.email}</button>}
          <small>{copy[language].terms}</small>
        </fieldset>
      </form>
      <div ref={captcha} />
    </>
  );
}
