import { Helmet } from 'react-helmet-async';

import { FirebaseVerifyView } from 'src/sections/auth/firebase/firebase-verify-view';

export default function Page() {
  return (
    <>
      <Helmet><title>Just Married</title></Helmet>
      <FirebaseVerifyView />
    </>
  );
}
