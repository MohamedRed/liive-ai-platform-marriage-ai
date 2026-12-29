import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { createPortal } from 'react-dom';
import { getFunctions, httpsCallable } from 'firebase/functions';
import { deleteUser } from 'firebase/auth';
import { useEffect, useRef, useState } from 'react';

import { AUTH, firebaseApp } from 'src/lib/firebase';
import { copy } from 'src/sections/auth/firebase/registration/copy';

import { removalCopy } from './removal-copy';

import '../assistant/interview/review.css';
import './removal.css';

type Props = { uid: string; language: Language };

function Confirmation({ uid, language, close }: Props & { close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const lock = useRef(false);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<'failed' | 'recent'>();
  const text = removalCopy[language];

  useEffect(() => {
    const modal = dialog.current!;
    modal.showModal();
    return () => modal.close();
  }, []);

  async function remove() {
    const owner = AUTH.currentUser;
    if (!accepted || lock.current || !owner || owner.uid !== uid) return;
    lock.current = true;
    setBusy(true);
    setError(undefined);
    try {
      const check = httpsCallable<Record<string, never>, { projectId: string }>(
        getFunctions(firebaseApp), 'userFunctions-checkAccountRemoval'
      );
      const { data } = await check({});
      if (data.projectId !== firebaseApp.options.projectId || AUTH.currentUser !== owner) {
        throw new Error('Session changed.');
      }
      await deleteUser(owner);
      close();
    } catch (failure) {
      const recent = failure instanceof Error && 'code' in failure && failure.code === 'auth/requires-recent-login';
      setError(recent ? 'recent' : 'failed');
      setAccepted(false);
      setBusy(false);
      lock.current = false;
    }
  }

  return (
    <dialog className="jm-review jm-removal" aria-labelledby="jm-removal-title" ref={dialog} lang={language}
      dir={language === 'ar' ? 'rtl' : 'ltr'} onCancel={event => lock.current ? event.preventDefault() : close()}>
      <h1 id="jm-removal-title">{text.title}</h1>
      <p>{text.effect}</p>
      <p>{text.retained}</p>
      <label>
        <input type="checkbox" checked={accepted} disabled={busy} onChange={event => setAccepted(event.target.checked)} />
        {text.acknowledge}
      </label>
      {error && <p role="alert">{text[error]}</p>}
      <footer>
        <button type="button" onClick={close} disabled={busy}>{text.cancel}</button>
        <button type="button" onClick={remove} disabled={busy || !accepted}>
          {busy ? copy[language].busy : text.confirm}
        </button>
      </footer>
    </dialog>
  );
}

export function AccountRemoval({ uid, language }: Props) {
  const [owner, setOwner] = useState<string>();
  const project = import.meta.env.VITE_JM_DELETION_SANDBOX_PROJECT;
  if (!project || firebaseApp.options.projectId !== project) return null;
  return (
    <>
      <div className="jm-delete-entry" lang={language} dir={language === 'ar' ? 'rtl' : 'ltr'}>
        <button type="button" onClick={() => setOwner(uid)}>{removalCopy[language].open}</button>
      </div>
      {owner === uid && createPortal(
        <Confirmation uid={uid} language={language} close={() => setOwner(undefined)} />, document.body
      )}
    </>
  );
}
