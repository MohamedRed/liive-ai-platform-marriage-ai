import {lazy, Suspense} from 'react';
import {Navigate, useRoutes} from 'react-router-dom';

import { GuestGuard } from 'src/auth/guard';

import {SplashScreen} from 'src/components/loading-screen';

import {authRoutes} from './auth';
import {mainRoutes} from './main';
import {authDemoRoutes} from './auth-demo';
import {dashboardRoutes} from './dashboard';
import {componentsRoutes} from './components';

// ----------------------------------------------------------------------

const HomePage = lazy(() => import('src/pages/auth/firebase/sign-up'));

export function Router() {
  return useRoutes([
    {
      path: '/',
      element: (
        <Suspense fallback={<SplashScreen />}>
          <GuestGuard><HomePage /></GuestGuard>
        </Suspense>
      ),
    },

    // Auth
    ...authRoutes,
    ...authDemoRoutes,

    // Dashboard
    ...dashboardRoutes,

    // Main
    ...mainRoutes,

    // Components
    ...componentsRoutes,

    // No match
    { path: '*', element: <Navigate to="/404" replace /> },
  ]);
}
