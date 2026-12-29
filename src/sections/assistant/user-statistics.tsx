import type { DialogProps } from './proposals/dialog';

import { ProposalDialog } from './proposals/dialog';
import { MatchSummaryWidget } from './match-summary-widget';

export function UserStatistics({ isOpen, onClose }: DialogProps) {
  if (!isOpen) return null;
  return (
    <ProposalDialog title="stats" onClose={onClose}>
      {language => <MatchSummaryWidget language={language} />}
    </ProposalDialog>
  );
}
