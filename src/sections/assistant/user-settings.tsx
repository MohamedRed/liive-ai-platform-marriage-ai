import type { Language } from 'src/sections/auth/firebase/registration/copy';
import type { Period } from 'src/notifications/hours';
import type { DialogProps } from './proposals/dialog';

import { useEffect, useState, useRef } from 'react';
import { onAuthStateChanged } from 'firebase/auth';
import { getFunctions, httpsCallable } from 'firebase/functions';

import { AUTH, firebaseApp } from 'src/lib/firebase';
import { CONFIG } from 'src/config-global';
import { localLink } from 'src/sections/auth/firebase/registration/access';
import { alertCopy } from 'src/notifications/copy';
import { DeliveryHours } from 'src/notifications/hours';
import { registerBrowser } from 'src/notifications/device';

import { ProposalDialog } from './proposals/dialog';

import 'src/notifications/settings.css';

type Choice = { enabled: boolean; revision: string; verified: boolean; hours: Period[] | null };

function Alerts({ language }: { language: Language }) {
  const t = alertCopy[language];
  const [choice, setChoice] = useState<Choice>();
  const [owner, setOwner] = useState<string>();
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reload, refresh] = useState(0);
  const alive = useRef(false);
  useEffect(() => {
    alive.current = true;
    let count = 0;
    const unsubscribe = onAuthStateChanged(AUTH, async user => {
      const run = ++count;
      setBusy(false);
      setOwner(user?.uid);
      setChoice(undefined);
      setError(!user);
      if (!user) return;
      try {
        const read = httpsCallable<Record<string, never>, Choice>(getFunctions(firebaseApp), 'marriageFunctions-getReviewAlerts');
        const { data } = await read({});
        if (run === count && AUTH.currentUser === user) setChoice(data);
      } catch {
        if (run === count) setError(true);
      }
    });
    return () => { alive.current = false; count++; unsubscribe(); };
  }, [reload]);

  async function save(enabled: boolean) {
    const user = AUTH.currentUser;
    if (busy || !choice || !user || user.uid !== owner) return;
    const current = () => alive.current && AUTH.currentUser === user;
    setBusy(true);
    try {
      const request = enabled
        ? { enabled, revision: choice.revision, platform: 'web', hours: choice.hours, fcmToken: await registerBrowser(current) }
        : { enabled, revision: choice.revision };
      if (!current()) return;
      const update = httpsCallable<unknown, { enabled: boolean }>(getFunctions(firebaseApp), 'marriageFunctions-setReviewAlerts');
      const response = await update(request);
      if (response.data.enabled !== enabled) throw Error('Unconfirmed');
      if (current()) refresh(i => i + 1);
    } catch {
      if (current()) { setBusy(false); setError(true); }
    }
  }

  if (error) return (
    <>
      <p role="alert">{t.failure}</p>
      <button type="button" onClick={() => refresh(i => i + 1)}>{t.reload}</button>
    </>
  );
  if (!choice || !owner || owner !== AUTH.currentUser?.uid) return <p role="status">{t.saving}</p>;
  const valid = choice.hours?.every(row => row.days.length && row.start !== row.end);
  return (
    <>
      <p role="status">{choice.enabled ? t.on : t.off}</p>
      {choice.enabled && (
        <button type="button" disabled={busy} onClick={() => save(false)}>{t.disable}</button>
      )}
      {!choice.verified && <p>{t.verify}</p>}
      {choice.hours === null && <p role="alert">{t.failure}</p>}
      {choice.verified && choice.hours !== null && (
        <fieldset disabled={busy} className="jm-alert-options">
          <DeliveryHours language={language} value={choice.hours}
            change={hours => setChoice({ ...choice, hours })} />
          <p>{t.intro}</p>
          <footer>
            <button type="button" disabled={busy || !valid} onClick={() => save(true)}>{t.enable}</button>
          </footer>
        </fieldset>
      )}
    </>
  );
}

type Props = DialogProps & { initialLanguage?: Language; wali?: boolean };

export function UserSettings({ isOpen, onClose, initialLanguage, wali }: Props) {
  const project = import.meta.env.VITE_JM_ALERTS_SANDBOX_PROJECT;
  if (!isOpen) return null;
  return (
    <ProposalDialog title="settings" initialLanguage={initialLanguage} onClose={onClose}>
      {language => (
        <div className="jm-settings">
          {!wali && (
            <>
              <h2>{alertCopy[language].privacy}</h2>
              <a href={localLink(CONFIG.site.basePath + '/auth/firebase/participation', language)}>{alertCopy[language].network}</a>
            </>
          )}
          <h2>{alertCopy[language].alerts}</h2>
          {project && project === firebaseApp.options.projectId
            ? <Alerts language={language} />
            : <p>{alertCopy[language].unavailable}</p>}
        </div>
      )}
    </ProposalDialog>
  );
}
