import type { Language } from 'src/sections/auth/firebase/registration/copy';
import type { Answer } from './hooks/use-profile';

import { useEffect, useRef, useState } from 'react';
import { accountCopy } from '../assistant/account-copy';

type Props = {
  targetId?: string;
  questions: Record<string, Answer>;
  language: Language;
  edit: (id: string, row: Answer) => void;
};

export function QAVerticalStepper({ targetId, questions, language, edit }: Props) {
  const target = useRef<HTMLElement>(null);
  const targetSection = targetId && questions[targetId] ? questions[targetId].section || '' : undefined;
  const [expanded, setExpanded] = useState(targetSection);
  useEffect(() => {
    setExpanded(targetSection);
  }, [targetId, targetSection]);
  useEffect(() => {
    if (expanded === targetSection) target.current?.scrollIntoView({ block: 'center' });
  }, [expanded, targetId, targetSection]);
  const text = accountCopy[language];
  const groups = new Map<string, [string, Answer][]>();
  const entries = Object.entries(questions);
  entries.sort(([, a], [, b]) => (a.createdAt?.seconds ?? 0) - (b.createdAt?.seconds ?? 0));
  for (const entry of entries) {
    const section = entry[1].section || '';
    if (!groups.has(section)) groups.set(section, []);
    groups.get(section)!.push(entry);
  }
  if (!groups.size) return <p>{text.empty}</p>;
  return (
    <>
      {Array.from(groups, ([section, rows]) => (
        <details key={section} open={expanded === section}>
          <summary dir="auto" onClick={event => {
            event.preventDefault();
            setExpanded(current => current === section ? undefined : section);
          }}>{section || text.other}</summary>
          {rows.map(([id, row]) => (
            <article key={id} ref={targetId === id ? target : undefined}>
              <h2 dir="auto">{row.question}</h2>
              <p dir="auto">{row.answer}</p>
              <button type="button" onClick={() => edit(id, row)}>{text.edit}</button>
            </article>
          ))}
        </details>
      ))}
    </>
  );
}
