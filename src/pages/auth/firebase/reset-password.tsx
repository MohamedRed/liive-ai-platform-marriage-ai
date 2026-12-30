import { Helmet } from 'react-helmet-async';

import { FirebaseResetPasswordView } from 'src/sections/auth/firebase/firebase-reset-password-view';

export default function Page() {
  return (
    <>
      <Helmet><title>Just Married</title></Helmet>
      <FirebaseResetPasswordView />
    </>
  );
}
