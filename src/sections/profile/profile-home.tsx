import type { QuestionsAnswers } from '@livve-1/database-types';

import { useAuthContext } from 'src/auth/hooks';

import { QAVerticalStepper } from './qa-vertical-stepper';

type ProfileHomeProps = { questionId?: string; qasData: QuestionsAnswers | null; isLoading: boolean };

export function ProfileHome({ questionId, qasData, isLoading }: ProfileHomeProps) {
  const uid = useAuthContext().user?.uid;
  return <QAVerticalStepper key={uid} targetId={questionId} qasData={qasData} isLoading={isLoading} userId={uid} />;
}
