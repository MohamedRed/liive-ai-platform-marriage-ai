import { useState } from 'react';

import { copy } from './registration/copy';
import { accessCopy } from './registration/access-copy';
import { AccessLayout, entryLanguage, SignInLink } from './registration/access';

export function FirebaseVerifyView() {
  const [language, setLanguage] = useState(entryLanguage);
  const labels = accessCopy[language];
  const text = copy[language];
  return (
    <AccessLayout language={language} onChange={setLanguage} heading={text.check} intro={text.sent}>
      <SignInLink language={language} label={labels.back} />
    </AccessLayout>
  );
}
