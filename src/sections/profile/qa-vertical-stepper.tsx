import type { QuestionsAnswers } from '@livve-1/database-types';
import type { Review } from '../assistant/interview/review-channel';

import { useEffect, useRef, useState } from 'react';
import { Accordion, AccordionDetails, AccordionSummary, Box, Button, Typography } from '@mui/material';

import { AnswerReview } from '../assistant/interview/answer-review';
import { confirmAnswer } from '../assistant/interview/api';

type Props = { targetId?: string; qasData: QuestionsAnswers | null; isLoading: boolean; userId: string | undefined };
type Row = QuestionsAnswers['questions'][string] & { revision?: string };

export function QAVerticalStepper({ targetId, qasData, isLoading, userId }: Props) {
  const [editing, setEditing] = useState<Review | null>(null);
  const target = useRef<HTMLDivElement>(null);
  const targetSection = targetId && qasData?.questions[targetId]?.section;
  const [expanded, setExpanded] = useState<string | false>(false);
  useEffect(() => {
    if (targetId && targetSection) setExpanded(targetSection);
  }, [targetId, targetSection]);
  useEffect(() => {
    if (!isLoading && expanded && expanded === targetSection) {
      target.current?.scrollIntoView({ block: 'center' });
    }
  }, [expanded, targetId, targetSection, isLoading]);
  if (isLoading) return <p>Loading your profile…</p>;
  if (!userId || qasData?.userId !== userId) return null;
  const groups = new Map<string, [string, Row][]>();
  const entries = Object.entries(qasData.questions);
  entries.sort(([, a], [, b]) => a.createdAt.seconds - b.createdAt.seconds);
  for (const entry of entries) {
    const section = entry[1].section || 'Other answers';
    if (!groups.has(section)) groups.set(section, []);
    groups.get(section)!.push(entry);
  }

  function edit(questionId: string, row: Row, uid: string) {
    const requestId = crypto.randomUUID();
    setEditing({
      requestId, question: row.question, answer: row.answer,
      discard: () => setEditing(null),
      async confirm(answer) {
        await confirmAnswer(uid, {
          source: 'profile', requestId, questionId, answer, expectedRevision: row.revision ?? 'legacy',
        });
        setEditing(null);
      },
    });
  }

  return (
    <>
      {editing && <AnswerReview key={editing.requestId} review={editing} editing />}
      {!groups.size && <p>Your confirmed answers will appear here.</p>}
      {Array.from(groups, ([section, rows]) => (
        <Accordion key={section} expanded={expanded === section}
          onChange={(_, open) => setExpanded(open ? section : false)}>
          <AccordionSummary>{section}</AccordionSummary>
          <AccordionDetails>
            {rows.map(([id, row]) => (
              <Box key={id} ref={targetId === id ? target : undefined} sx={{ mb: 3, overflowWrap: 'anywhere' }}>
                <Typography variant="subtitle1" dir="auto">{row.question}</Typography>
                <Typography dir="auto" sx={{ whiteSpace: 'pre-wrap' }}>{row.answer}</Typography>
                <Button onClick={() => edit(id, row, userId)}>Edit answer</Button>
              </Box>
            ))}
          </AccordionDetails>
        </Accordion>
      ))}
    </>
  );
}
