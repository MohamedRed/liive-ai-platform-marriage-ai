import { Helmet } from 'react-helmet-async';

import { FirebaseSignUpView } from 'src/sections/auth/firebase/firebase-sign-up-view';

export default function Page() {
  return (
    <>
      <Helmet><title>Just Married</title></Helmet>
      <FirebaseSignUpView />
    </>
  );
}
