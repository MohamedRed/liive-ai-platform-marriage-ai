import { Helmet } from 'react-helmet-async';

import { FirebaseSignInView } from 'src/sections/auth/firebase/firebase-sign-in-view';

export default function Page() {
  return (
    <>
      <Helmet><title>Just Married</title></Helmet>
      <FirebaseSignInView />
    </>
  );
}
