import { useState, useEffect } from 'react';

import { paths } from 'src/routes/paths';
import { CONFIG } from 'src/config-global';

import { signInWithGoogle, signInWithGithub, signInWithTwitter } from 'src/auth/context/firebase/action';
import { discardEntry, entryCode } from 'src/auth/context/firebase/referral-entry';
import { finishSocialSignup, startEmailSignup } from 'src/auth/context/firebase/registration';

import { Registration } from './registration/registration';

const providers = { Google: signInWithGoogle, GitHub: signInWithGithub, Twitter: signInWithTwitter };

export function FirebaseSignUpView() {
  const [code] = useState(entryCode);
  useEffect(discardEntry, []);

  return (
    <Registration
      referral={code}
      signInPath={CONFIG.site.basePath + paths.auth.firebase.signIn}
      startEmail={startEmailSignup}
      startSocial={async (provider, referral) => {
        const credential = await providers[provider]();
        return finishSocialSignup(credential, referral);
      }}
    />
  );
}
