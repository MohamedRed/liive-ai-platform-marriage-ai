import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { copy } from 'src/sections/auth/firebase/registration/copy';
import { proposalCopy } from 'src/sections/assistant/proposals/copy';
import { MatchSummaryWidget } from 'src/sections/assistant/match-summary-widget';

import { useProfile } from '../hooks/use-profile';
import { ProfileHome } from '../profile-home';

export function UserProfileView({ questionId, language = 'en' }: { questionId?: string; language?: Language }) {
  const profile = useProfile();
  if (profile?.failed) return <p role="alert">{proposalCopy[language].error}</p>;
  if (profile?.name === undefined || !profile.questions) return <p role="status">{copy[language].busy}</p>;
  return (
    <div className="jm-profile">
      {profile.name && <h2 dir="auto">{profile.name}</h2>}
      <MatchSummaryWidget language={language} />
      <ProfileHome key={profile.owner} uid={profile.owner} language={language}
        questionId={questionId} questions={profile.questions} />
    </div>
  );
}
