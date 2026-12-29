import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { copy } from 'src/sections/auth/firebase/registration/copy';

import { proposalCopy } from './proposals/copy';
import { percentage, useProposals } from './proposals/service';

import './proposals/styles.css';

export function MatchSummaryWidget({ language = 'en' }: { language?: Language }) {
  const { data, failed, reload } = useProposals('getMatchSummary');
  const text = proposalCopy[language];
  if (failed) return <>
    <p role="alert">{text.error}</p>
    <button onClick={reload}>{text.retry}</button>
  </>;
  if (!data) return <p role="status">{copy[language].busy}</p>;
  return (
    <dl className="jm-summary" lang={language} dir={language === 'ar' ? 'rtl' : 'ltr'}>
      <div><dt>{text.answered}</dt><dd>{data.answered.toLocaleString(language)}</dd></div>
      <div><dt>{text.count}</dt><dd>{data.proposals.toLocaleString(language)}</dd></div>
      {data.compatibility !== null &&
        <div><dt>{text.best}</dt><dd>{percentage(data.compatibility, language)}</dd></div>}
    </dl>
  );
}
