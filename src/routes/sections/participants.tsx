import { lazy, Suspense } from 'react';

import { AuthGuard, GuestGuard } from 'src/auth/guard';
import { OnboardingGuard } from 'src/auth/guard/onboarding-guard';
import { LoadingScreen } from 'src/components/loading-screen';

const AssistantPage = lazy(() => import('src/pages/dashboard/assistant'));
const OnboardingPage = lazy(() => import('src/pages/dashboard/onboarding'));

const Firebase = {
  Participation: lazy(() => import('src/sections/auth/firebase/registration/participation')),
  SignInPage: lazy(() => import('src/pages/auth/firebase/sign-in')),
  SignUpPage: lazy(() => import('src/pages/auth/firebase/sign-up')),
  VerifyPage: lazy(() => import('src/pages/auth/firebase/verify')),
  ResetPasswordPage: lazy(() => import('src/pages/auth/firebase/reset-password')),
};

export const authFirebase = {
  path: 'firebase',
  children: [
    {
      path: 'participation',
      element: <AuthGuard><Firebase.Participation /></AuthGuard>,
    },
    {
      path: 'sign-in',
      element: (
        <GuestGuard>
          <Firebase.SignInPage />
        </GuestGuard>
      ),
    },
    {
      path: 'sign-up',
      element: (
        <GuestGuard>
          <Firebase.SignUpPage />
        </GuestGuard>
      ),
    },
    {
      path: 'verify',
      element: <Firebase.VerifyPage />,
    },
    {
      path: 'reset-password',
      element: <Firebase.ResetPasswordPage />,
    },
  ],
};

export const participantRoutes = [
  {
    path: 'dashboard/assistant',
    element: (
      <AuthGuard>
        <OnboardingGuard pending={<LoadingScreen />}>
          <Suspense fallback={<LoadingScreen />}>
            <AssistantPage />
          </Suspense>
        </OnboardingGuard>
      </AuthGuard>
    ),
  },
  {
    path: 'dashboard/onboarding',
    element: (
      <AuthGuard>
        <Suspense fallback={<LoadingScreen />}>
          <OnboardingPage />
        </Suspense>
      </AuthGuard>
    ),
  },
];
