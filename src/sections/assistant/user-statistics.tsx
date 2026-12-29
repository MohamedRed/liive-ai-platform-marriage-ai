import type { Language } from 'src/sections/auth/firebase/registration/copy';
import type { DialogProps } from './proposals/dialog';

import { ProposalDialog } from './proposals/dialog';
import { MatchSummaryWidget } from './match-summary-widget';

export function UserStatistics({ isOpen, onClose, initialLanguage }: DialogProps & { initialLanguage?: Language }) {
  if (!isOpen) return null;
  return (
    <ProposalDialog initialLanguage={initialLanguage} title="stats" onClose={onClose}>
      {language => <MatchSummaryWidget language={language} />}
    </ProposalDialog>
  );
}
