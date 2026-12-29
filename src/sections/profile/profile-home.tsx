import type { Language } from 'src/sections/auth/firebase/registration/copy';
import type { Review } from '../assistant/interview/review-channel';
import type { Answer } from './hooks/use-profile';

import { useState } from 'react';

import { AnswerReview } from '../assistant/interview/answer-review';
import { confirmAnswer } from '../assistant/interview/api';

import { QAVerticalStepper } from './qa-vertical-stepper';

type Props = { uid: string; questionId?: string; questions: Record<string, Answer>; language: Language };

export function ProfileHome({ uid, questionId, questions, language }: Props) {
  const [editing, setEditing] = useState<Review | null>(null);
  function edit(id: string, row: Answer) {
    const requestId = crypto.randomUUID();
    setEditing({
      requestId, question: row.question, answer: row.answer,
      discard: () => setEditing(null),
      async confirm(answer) {
        await confirmAnswer(uid, {
          source: 'profile', requestId, questionId: id, answer, expectedRevision: row.revision ?? 'legacy',
        });
        setEditing(null);
      },
    });
  }
  return (
    <>
      {editing && <AnswerReview key={editing.requestId} review={editing} initialLanguage={language} editing />}
      <QAVerticalStepper targetId={questionId} questions={questions} language={language} edit={edit} />
    </>
  );
}
