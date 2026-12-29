import type { ReactNode } from 'react';
import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { useRef, useEffect, useState, useId } from 'react';
import { copy, languages } from 'src/sections/auth/firebase/registration/copy';

import { alertCopy } from 'src/notifications/copy';
import { accountCopy } from '../account-copy';
import { waliCopy } from '../wali/copy';
import { proposalCopy } from './copy';

import '../interview/review.css';
import './styles.css';

export type DialogProps = { isOpen: boolean; onClose: () => void };

type Props = {
  onClose: () => void;
  title: 'title' | 'stats' | 'wali' | 'settings' | 'profile';
  initialLanguage?: Language;
  children: (language: Language) => ReactNode;
};

export function ProposalDialog({ onClose, title, children, initialLanguage = 'en' }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const heading = useId();
  const [language, setLanguage] = useState<Language>(initialLanguage);
  const text = proposalCopy[language];
  const titles = { ...text, profile: accountCopy[language].profile, wali: waliCopy[language].title, settings: alertCopy[language].title };
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog className="jm-review jm-proposals" ref={ref} aria-labelledby={heading} lang={language}
      dir={language === 'ar' ? 'rtl' : 'ltr'} onCancel={onClose}>
      <header>
        <span dir="ltr">Just Married</span>
        <select value={language} aria-label={copy[language].language}
          onChange={event => setLanguage(event.target.value as Language)}>
          {Object.entries(languages).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select>
      </header>
      <h1 id={heading}>{titles[title]}</h1>
      {children(language)}
      <div className="jm-close"><button type="button" onClick={onClose}>{text.close}</button></div>
    </dialog>
  );
}
