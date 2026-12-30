import { Helmet } from 'react-helmet-async';
import { OnboardingView } from '../../sections/onboarding/view';

export default function OnboardingPage() {
  return (
    <>
      <Helmet>
        <title>Identity verification | Just Married</title>
      </Helmet>

      <OnboardingView />
    </>
  );
} 