import type { DialogProps } from './proposals/dialog';
import type { Action, Proposal, Review } from './proposals/service';
import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { useState } from 'react';
import { copy } from 'src/sections/auth/firebase/registration/copy';

import { Conversation } from './proposals/conversation';
import { proposalCopy } from './proposals/copy';
import { ProposalDialog } from './proposals/dialog';
import { decide, percentage, useProposals } from './proposals/service';

export type VideoRequest = { wali: boolean; uid: string; revision: string; language: Language };
type VideoAction = { initialLanguage?: Language; onVideo?: (request: VideoRequest) => void };

function Decision({ uid, row, language, multiple, onVideo }: VideoAction & {
  uid: string; row: Proposal | Review; language: Language; multiple: boolean;
}) {
  const [confirming, setConfirming] = useState<'end' | 'block' | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(false);
  const text = proposalCopy[language];
  const review = 'userId' in row;
  const positive = review ? text.approve : text.accept;
  const recorded = review ? row.approved : row.accepted;
  const negative = recorded ? text.withdraw : text.decline;
  const status = review ? text.approved : row.introduced ? text.introduced : text.accepted;

  async function submit(action: Action) {
    if (pending) return;
    setPending(true);
    try {
      await decide(uid, row, action);
    } catch {
      setPending(false);
      setError(true);
    }
  }

  return (
    <article>
      <h2>
        {review ? text.review : row.compatibility === null ? text.title :
          <>{text.estimate} <bdi>{percentage(row.compatibility, language)}</bdi></>}
        {(multiple || review) && <small dir="ltr"> #{row.revision.slice(0, 6).toUpperCase()}</small>}
      </h2>
      {recorded && <p>{status}</p>}
      {row.introduced && recorded && !pending && !confirming && !error &&
        <Conversation key={uid + row.revision} uid={uid} row={row} language={language} />}
      {row.introduced && onVideo && !pending && !confirming && !error &&
        <button onClick={() => onVideo({ uid, wali: review, revision: row.revision, language })}>{text.video}</button>}
      {error && <p role="alert">{text.error}</p>}
      {confirming && <p>{confirming === 'block' ? text.blockNote : text.confirm}</p>}
      <footer className={confirming ? 'jm-end' : ''}>
        {!confirming && !recorded &&
          <button disabled={pending} onClick={() => submit('accept')}>{positive}</button>}
        {confirming !== 'block' &&
          <button className={recorded && !confirming ? 'jm-withdraw' : undefined}
            disabled={pending} onClick={() => confirming ? submit('end') : setConfirming('end')}>
            {negative}
          </button>}
        {!review && confirming !== 'end' &&
          <button disabled={pending} onClick={() => confirming ? submit('block') : setConfirming('block')}>
            {text.block}
          </button>}
        {confirming === 'block' &&
          <button disabled={pending} onClick={() => submit('report')}>{text.report}</button>}
        {confirming && <button disabled={pending} onClick={() => setConfirming(null)}>{text.cancel}</button>}
      </footer>
    </article>
  );
}

function Proposals({ language, onVideo }: VideoAction & { language: Language }) {
  const proposals = useProposals('getMatchOverview');
  const reviews = useProposals('getWaliReviews');
  const text = proposalCopy[language];
  if (proposals.failed || reviews.failed) {
    return <>
      <p role="alert">{text.error}</p>
      <button onClick={() => { proposals.reload(); reviews.reload(); }}>{text.retry}</button>
    </>;
  }
  const { uid } = proposals;
  if (!uid || uid !== reviews.uid || !proposals.data || !reviews.data) return <p role="status">{copy[language].busy}</p>;
  const rows = [...proposals.data, ...reviews.data];
  return (
    <>
      {proposals.data.some(row => !row.introduced) && <p>{text.note}</p>}
      {!rows.length && <p>{text.empty}</p>}
      {rows.map(row => <Decision key={row.revision} uid={uid} row={row} language={language} onVideo={onVideo} multiple={rows.length > 1} />)}
    </>
  );
}

export function MatchMaking({ isOpen, onClose, onVideo, initialLanguage }: DialogProps & VideoAction) {
  if (!isOpen) return null;
  return (
    <ProposalDialog initialLanguage={initialLanguage} title="title" onClose={onClose}>
      {language => <Proposals language={language} onVideo={onVideo} />}
    </ProposalDialog>
  );
}
