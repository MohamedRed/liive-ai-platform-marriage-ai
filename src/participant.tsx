import { mount } from './mount';
import { lazy, Suspense, useState } from 'react';
import { FirebaseAppProvider } from 'reactfire';
import { Navigate, useRoutes } from 'react-router-dom';

import { firebaseApp } from './lib/firebase';
import { GuestGuard } from './auth/guard';
import { AuthProvider } from './auth/context/firebase/auth-provider';
import { LoadingScreen } from './components/loading-screen';
import { MotionLazy } from './components/animate/motion-lazy';
import { defaultSettings, SettingsProvider } from './components/settings';
import PWAUpdateNotification from './components/pwa-update-notification';
import { I18nProvider } from './locales/i18n-provider';
import { ThemeProvider } from './theme/theme-provider';
import { useScrollToTop } from './hooks/use-scroll-to-top';
import { authFirebase, participantRoutes } from './routes/sections/participants';
import { AccessLayout } from './sections/auth/firebase/registration/access';
import { entryLanguage, localLink } from './sections/auth/firebase/registration/language';

const SignUp = lazy(() => import('./pages/auth/firebase/sign-up'));

function PageNotFound() {
  const [language, change] = useState(entryLanguage);
  const [heading, intro, home] = {
    en: ['Page not found', 'Check the address or go back to Just Married.', 'Go to the home page'],
    sv: ['Sidan hittades inte', 'Kontrollera adressen eller gå tillbaka till Just Married.', 'Till startsidan'],
    fr: ['Page introuvable', 'Vérifiez l’adresse ou revenez sur Just Married.', 'Retour à l’accueil'],
    ar: ['الصفحة غير موجودة', 'تحقق من العنوان أو ارجع إلى Just Married.', 'العودة إلى الصفحة الرئيسية'],
  }[language];
  return (
    <AccessLayout language={language} onChange={change} heading={heading} intro={intro}>
      <div className="jm-sign-in"><a href={localLink('/', language)}>{home}</a></div>
    </AccessLayout>
  );
}

function ParticipantRouter() {
  useScrollToTop();
  const link = (path: string) => <Navigate replace to={localLink(path, entryLanguage())} />;
  return useRoutes([
    { path: '/', element: <GuestGuard><SignUp /></GuestGuard> },
    { path: 'auth', children: [authFirebase] },
    ...participantRoutes,
    { path: 'dashboard', element: link('/dashboard/assistant') },
    { path: 'wali/onboarding/:id', element: link('/dashboard/onboarding') },
    { path: '404', element: <PageNotFound /> },
    { path: '*', element: link('/404') },
  ]);
}

function ParticipantApp() {
  return (
    <I18nProvider>
      <AuthProvider>
        <FirebaseAppProvider firebaseApp={firebaseApp}>
          <SettingsProvider settings={defaultSettings}>
            <ThemeProvider>
              <MotionLazy>
                <PWAUpdateNotification />
                <Suspense fallback={<LoadingScreen />}>
                  <ParticipantRouter />
                </Suspense>
              </MotionLazy>
            </ThemeProvider>
          </SettingsProvider>
        </FirebaseAppProvider>
      </AuthProvider>
    </I18nProvider>
  );
}

mount(ParticipantApp);
