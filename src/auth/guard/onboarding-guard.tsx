import { Navigate } from 'react-router-dom';

import { useIdentityStatus } from 'src/sections/onboarding/identity-status';

import { entryLanguage, localLink } from 'src/sections/auth/firebase/registration/language';

import { useAuthContext } from '../hooks/use-auth-context';

export function OnboardingGuard({ children, pending }: { children: React.ReactNode; pending: React.ReactNode }) {
  const { user } = useAuthContext();
  const { state, role } = useIdentityStatus(user?.uid);
  if (state === 'loading') return <>{pending}</>;
  if (state !== 'verified' || role !== 'userId') {
    return <Navigate replace to={localLink('/dashboard/onboarding', entryLanguage())} />;
  }
  return <>{children}</>;
}
