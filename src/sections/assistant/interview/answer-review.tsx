import type { ReactNode } from 'react';
import type { Language } from 'src/sections/auth/firebase/registration/copy';
import type { InterviewRoom, Review, RoomAgent } from './review-channel';
import type { InterviewSession } from './api';

import { useEffect, useRef, useState } from 'react';

import { copy, languages } from 'src/sections/auth/firebase/registration/copy';

import { reviewCopy } from './copy';
import { registerInterview } from './review-channel';

import './review.css';

export function AnswerReview({ review, editing = false, initialLanguage = 'en', controls }: {
  review: Review; editing?: boolean; initialLanguage?: Language; controls?: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [answer, setAnswer] = useState(review.answer);
  const [language, setLanguage] = useState<Language>(initialLanguage);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(false);
  const text = reviewCopy[language];

  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  async function save() {
    if (pending || !answer.trim()) return;
    setPending(true);
    setError(false);
    try {
      await review.confirm(answer.trim());
    } catch {
      setError(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <dialog ref={ref} className="jm-review" aria-labelledby="review-heading" lang={language}
      dir={language === 'ar' ? 'rtl' : 'ltr'} onCancel={event => { event.preventDefault(); if (!pending) review.discard(); }}>
      <header>
        <span dir="ltr">Just Married</span>
        <select value={language} aria-label={copy[language].language}
          onChange={event => setLanguage(event.target.value as Language)}>
          {Object.entries(languages).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select>
      </header>
      <h1 id="review-heading">{editing ? text.edit : text.title}</h1>
      <p>{editing ? text.editNote : text.note}</p>
      <label htmlFor="review-answer" dir="auto">{review.question}</label>
      <textarea id="review-answer" dir="auto" aria-label={text.label} maxLength={2000} rows={5}
        disabled={pending} value={answer} onChange={event => setAnswer(event.target.value)} autoComplete="off" />
      {error && <p role="alert">{text.error}</p>}
      {controls}
      <footer>
        <button type="button" disabled={pending || !answer.trim()} onClick={save}>
          {pending ? text.saving : text.confirm}
        </button>
        <button type="button" disabled={pending} onClick={review.discard}>{text.discard}</button>
      </footer>
    </dialog>
  );
}

export function VoiceReview({ room, agent, session, language, controls }: {
  controls?: ReactNode;
  room: InterviewRoom; agent?: RoomAgent; session: InterviewSession | null; language: Language;
}) {
  const [review, setReview] = useState<Review | null>(null);
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    if (!agent || !session) return undefined;
    return registerInterview(room, agent, session, draft => {
      setReview(draft);
      if (draft) setExpired(false);
    }, () => setExpired(true));
  }, [room, agent, session]);
  if (review) return <AnswerReview key={review.requestId} review={review} initialLanguage={language} controls={controls} />;
  return expired ? <p role="status">{reviewCopy[language].expired}</p> : null;
}
