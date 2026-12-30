import type { Language } from 'src/sections/auth/firebase/registration/copy';
import type { DialogProps } from './proposals/dialog';

import { useEffect } from 'react';

import { UserProfileView } from '../profile/view/user-profile-view';
import { ProposalDialog } from './proposals/dialog';

type Props = DialogProps & { language: Language; questionId?: string };

export function UserProfile({ isOpen, onClose, language, questionId }: Props) {
  useEffect(() => {
    if (!isOpen) return undefined;
    const hide = () => { if (document.hidden) onClose(); };
    document.addEventListener('visibilitychange', hide);
    window.addEventListener('pagehide', onClose);
    return () => {
      document.removeEventListener('visibilitychange', hide);
      window.removeEventListener('pagehide', onClose);
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;
  return (
    <ProposalDialog initialLanguage={language} title="profile" onClose={onClose}>
      {lang => <UserProfileView language={lang} questionId={questionId} />}
    </ProposalDialog>
  );
}
