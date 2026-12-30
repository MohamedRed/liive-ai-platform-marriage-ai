import type { Language } from 'src/sections/auth/firebase/registration/copy';
import type { DialogProps } from './proposals/dialog';

import { useEffect, useRef, useState } from 'react';
import { onAuthStateChanged } from 'firebase/auth';
import { getFunctions, httpsCallable } from 'firebase/functions';

import { AUTH, firebaseApp } from 'src/lib/firebase';
import { copy } from 'src/sections/auth/firebase/registration/copy';
import { useIdentityStatus } from 'src/sections/onboarding/identity-status';

import { waliCopy } from './wali/copy';
import { proposalCopy } from './proposals/copy';
import { ProposalDialog } from './proposals/dialog';

import './wali/style.css';

const relationships = ['father', 'brother', 'uncle', 'other'] as const;
type Assignment = {
  relationship: typeof relationships[number] | null;
  reference: string;
  stage: 'invited' | 'claimed' | 'answered' | 'linked';
};
type Result = { assignments?: Assignment[]; code?: string; canClaim?: boolean };

function WaliForm({ uid, language }: { uid: string; language: Language }) {
  const text = waliCopy[language];
  const actions = proposalCopy[language];
  const { state, role } = useIdentityStatus(uid);
  const wali = role === 'waliId';
  const verified = state === 'verified';
  const [rows, setRows] = useState<Assignment[]>();
  const [canClaim, setCanClaim] = useState(false);
  const [receipt, setReceipt] = useState<{ value: string; invite: boolean }>();
  const [removing, setRemoving] = useState('');
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const generation = useRef(0);
  const locked = useRef(false);

  async function request(action: string, fields: Record<string, unknown> = {}) {
    if (locked.current || AUTH.currentUser?.uid !== uid) return;
    locked.current = true;
    const version = ++generation.current;
    const current = () => generation.current === version && AUTH.currentUser?.uid === uid;
    setBusy(true);
    setFailed(false);
    setReceipt(undefined);
    setRemoving('');
    try {
      const call = httpsCallable<Record<string, unknown>, Result>(getFunctions(firebaseApp), 'marriageFunctions-manageWali');
      if (action !== 'list') {
        const { data } = await call({ action, ...fields });
        if (!current()) return;
        if (data.code && !document.hidden) setReceipt({ value: data.code, invite: action === 'invite' });
      }
      const { data } = await call({ action: 'list' });
      if (current()) {
        setRows(data.assignments);
        setCanClaim(data.canClaim === true);
      }
    } catch {
      if (current()) { setRows(undefined); setFailed(true); }
    } finally {
      if (current()) { setBusy(false); locked.current = false; }
    }
  }

  useEffect(() => {
    void request('list');
    return () => { generation.current += 1; locked.current = false; };
  }, [uid]);

  const enterCode = (label: string) => (
    <label>{label}
      <input dir="ltr" name="code" autoComplete="off" autoCapitalize="none" spellCheck={false}
        pattern="[A-Za-z0-9_\x2D]{24}" maxLength={24} required />
    </label>
  );
  const joining = canClaim && (wali || (state === 'start' && !role));
  return (
    <div className="jm-wali" aria-busy={busy}>
      {receipt && <div role="status">
        <p>{receipt.invite ? text.share : text.reply}</p>
        <code dir="ltr">{receipt.value}</code>
      </div>}
      {failed && <p role="alert">{text.error}</p>}
      {!rows && busy && <p>{copy[language].busy}</p>}
      {rows?.map(({ reference, relationship, stage }) => (
        <article key={reference}>
          {relationship && <h2>{text[relationship]} {rows.length > 1 && <bdi>#{reference.slice(0, 6)}</bdi>}</h2>}
          <p>{text[stage]}</p>
          {removing === reference ? <>
            {stage === 'linked' && <p>{text.warning}</p>}
            <footer className="jm-end">
              <button disabled={busy} onClick={() => request('remove', { reference })}>
                {stage === 'linked' ? text.remove : text.cancel}
              </button>
              <button onClick={() => setRemoving('')}>{actions.cancel}</button>
            </footer>
          </> : <>
            {!verified && stage !== 'linked' && <p>{text.verify}</p>}
            {wali && verified && stage !== 'linked' &&
              <button disabled={busy} onClick={() => request('attest', { reference, confirmRelationship: true })}>
                {text.attest}
              </button>}
            {!wali && verified && stage === 'answered' &&
              <form onSubmit={event => {
                event.preventDefault();
                const code = new FormData(event.currentTarget).get('code');
                event.currentTarget.reset();
                void request('confirm', { reference, code, confirmRelationship: true });
              }}>
                {enterCode(text.response)}
                <button disabled={busy}>{text.confirm}</button>
              </form>}
            <button disabled={busy} onClick={() => setRemoving(reference)}>
              {stage === 'linked' ? text.remove : text.cancel}
            </button>
          </>}
        </article>
      ))}
      {rows && !rows.length && (joining || verified) && <p>{text.purpose}</p>}
      {rows && ((joining && rows.every(row => row.stage === 'linked')) || (!wali && verified && !rows.length)) &&
        <form onSubmit={event => {
          event.preventDefault();
          const data = new FormData(event.currentTarget);
          const relationship = data.get('relationship');
          event.currentTarget.reset();
          if (joining) void request('claim', { relationship, code: data.get('code'), waliOnly: true });
          else void request('invite', { relationship });
        }}>
          {joining && <p>{text.role}</p>}
          {joining && enterCode(text.invitation)}
          <label>{text.relationship}
            <select name="relationship" defaultValue="" required>
              <option value="" disabled>—</option>
              {relationships.map(key => <option key={key} value={key}>{text[key]}</option>)}
            </select>
          </label>
          <button disabled={busy}>{joining ? text.claim : text.invite}</button>
        </form>}
      {rows && !rows.length && !joining && !verified && <p>{text.verify}</p>}
      {(failed || Boolean(rows?.length)) &&
        <button disabled={busy} onClick={() => request('list')}>{actions.retry}</button>}
    </div>
  );
}

export function WaliCreateView({ isOpen, onClose, language }: DialogProps & { language?: Language }) {
  const uid = AUTH.currentUser?.uid;
  useEffect(() => {
    if (!isOpen) return undefined;
    const stop = onAuthStateChanged(AUTH, user => { if (!user || user.uid !== uid) onClose(); });
    const hide = () => { if (document.hidden) onClose(); };
    document.addEventListener('visibilitychange', hide);
    window.addEventListener('pagehide', onClose);
    return () => {
      stop();
      document.removeEventListener('visibilitychange', hide);
      window.removeEventListener('pagehide', onClose);
    };
  }, [isOpen, uid, onClose]);
  if (!isOpen || !uid) return null;
  return (
    <ProposalDialog onClose={onClose} title="wali" initialLanguage={language}>
      {lang => <WaliForm key={uid} uid={uid} language={lang} />}
    </ProposalDialog>
  );
}
