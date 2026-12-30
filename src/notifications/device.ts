import { getMessaging, getToken, isSupported } from 'firebase/messaging';

import { CONFIG } from 'src/config-global';
import { firebaseApp } from 'src/lib/firebase';

export async function registerBrowser(current: () => boolean) {
  const key = CONFIG.firebase.vapidKey;
  if (!current() || !key || !window.isSecureContext || !('Notification' in window)) {
    throw Error('Unavailable');
  }
  const permission = await Notification.requestPermission();
  if (permission !== 'granted' || !current() || !(await isSupported()) || !current()) {
    throw Error('Unavailable');
  }
  const registration = await navigator.serviceWorker.register('/jm-alerts/worker.js', { scope: '/jm-alerts/' });
  if (!current()) throw Error('Unavailable');
  const token = await getToken(getMessaging(firebaseApp), { vapidKey: key, serviceWorkerRegistration: registration });
  if (!token || !current()) throw Error('Unavailable');
  return token;
}
