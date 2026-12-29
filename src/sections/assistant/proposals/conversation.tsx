import type { Language } from 'src/sections/auth/firebase/registration/copy';
import type { Proposal, Review } from './service';

import { useEffect, useRef, useState } from 'react';
import { getFunctions, httpsCallable } from 'firebase/functions';
import { AUTH, firebaseApp } from 'src/lib/firebase';
import { copy } from 'src/sections/auth/firebase/registration/copy';

import { conversationCopy } from './conversation-copy';

type Message = { id: string; fromParticipant: boolean; body: string };
type Page = { chatId: string; messages: Message[] };
type Receipt = { chatId: string; messageId: string; status: string };
type Submission = { message: string; idempotencyKey: string };
type Props = { uid: string; row: Proposal | Review; language: Language };

function valid(page: Page, chatId: string) {
  const rows = page.messages;
  return page.chatId === chatId && Array.isArray(rows) && rows.length <= 50 &&
    rows.every(item => typeof item.id === 'string' && Boolean(item.id) &&
      typeof item.fromParticipant === 'boolean' && typeof item.body === 'string' &&
      item.body.trim() && item.body.length <= 2000) &&
    new Set(rows.map(item => item.id)).size === rows.length;
}

export function Conversation({ uid, row, language }: Props) {
  const text = conversationCopy[language];
  const review = 'userId' in row;
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [rows, setRows] = useState<Message[]>();
  const [draft, setDraft] = useState('');
  const [uncertain, setUncertain] = useState(false);
  const version = useRef(0);
  const working = useRef(false);
  const pending = useRef<Submission>();
  const expiry = useRef<number>();
  const end = useRef(0);

  function invalidate() {
    version.current += 1;
    working.current = false;
    pending.current = undefined;
    window.clearTimeout(expiry.current);
  }

  function close() {
    invalidate();
    setDraft('');
    setRows(undefined);
    setOpen(false);
    setUncertain(false);
    setBusy(false);
    setFailed(false);
  }

  useEffect(() => {
    const hide = () => { if (document.hidden) close(); };
    document.addEventListener('visibilitychange', hide);
    window.addEventListener('pagehide', close);
    return () => {
      invalidate();
      document.removeEventListener('visibilitychange', hide);
      window.removeEventListener('pagehide', close);
    };
  }, []);

  async function load(sending = false) {
    const user = AUTH.currentUser;
    if (!user || user.uid !== uid || document.hidden || !row.introduced) { close(); return; }
    if (working.current || (sending && review)) return;
    if (sending && Date.now() >= end.current) { close(); return; }
    const message = draft.trim();
    if (sending && !pending.current && (!rows || !message || message.length > 2000)) return;
    const attempt = ++version.current;
    const current = () => attempt === version.current && AUTH.currentUser === user && !document.hidden;
    working.current = true;
    setBusy(true);
    setFailed(false);
    setOpen(true);
    setRows(undefined);
    const address = review ? { userId: row.userId, matchedUserId: row.matchedUserId } : { matchedUserId: row.id };
    const target = { ...address, revision: row.revision };
    const chatId = 'marriage_chat_' + row.revision;
    try {
      const api = getFunctions(firebaseApp);
      if (sending) {
        const send = httpsCallable<typeof target & Submission, Receipt>(api, 'marriageFunctions-sendSupervisedChatMessage');
        pending.current ??= { message, idempotencyKey: crypto.randomUUID() };
        const { data } = await send({ ...target, ...pending.current });
        if (!current()) return;
        if (data.status !== 'sent' || data.chatId !== chatId || !/^[a-f0-9]{64}$/.test(data.messageId)) {
          throw Error('Invalid receipt');
        }
        pending.current = undefined;
        setUncertain(false);
        setDraft('');
      }
      const read = httpsCallable<typeof target, Page>(api, 'marriageFunctions-getSupervisedChatMessages');
      const { data } = await read(target);
      if (!current()) return;
      if (!valid(data, chatId)) throw Error('Invalid conversation');
      setRows(data.messages);
      window.clearTimeout(expiry.current);
      end.current = Date.now() + 60000;
      expiry.current = window.setTimeout(close, 60000);
    } catch {
      if (current()) {
        setUncertain(Boolean(pending.current));
        setFailed(true);
        setDraft('');
      }
    } finally {
      if (current()) { working.current = false; setBusy(false); }
    }
  }

  if (!open) return <div className="jm-conversation"><button onClick={() => load()}>{text.chatOpen}</button></div>;
  return (
    <section className="jm-conversation" aria-label={text.chatOpen} aria-busy={busy}>
      <p>{review ? text.chatReadOnly : text.chatNote}</p>
      {busy && <p role="status">{copy[language].busy}</p>}
      {failed && !uncertain && <p role="alert">{text.chatError}</p>}
      {uncertain && <p role="alert">{text.chatUncertain}</p>}
      {rows && !rows.length && <p>{text.chatEmpty}</p>}
      {rows?.length === 50 && <p>{text.chatLatest}</p>}
      {rows && rows.length > 0 && <ol>
        {rows.map(item => <li key={item.id}>
          <strong>{item.fromParticipant ? review ? text.chatMember : text.chatYou : text.chatOther}</strong>
          <div dir="auto">{item.body}</div>
        </li>)}
      </ol>}
      {rows && !review && !uncertain && <label>
        {text.chatInput}
        <textarea dir="auto" autoComplete="off" maxLength={2000} rows={3} value={draft}
          onChange={event => setDraft(event.target.value)} />
      </label>}
      <div>
        {!review && (rows || uncertain) && <button disabled={busy || (!uncertain && !draft.trim())}
          onClick={() => load(true)}>{uncertain ? text.chatRetry : text.chatSend}</button>}
        <button disabled={busy} onClick={() => load()}>{text.chatRefresh}</button>
        <button onClick={close}>{text.chatClose}</button>
      </div>
    </section>
  );
}
