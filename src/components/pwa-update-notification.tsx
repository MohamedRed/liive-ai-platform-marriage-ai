import { useRegisterSW } from 'virtual:pwa-register/react';

import { Alert, Button, Snackbar } from '@mui/material';

const messages = {
  en: ['Save your work in all Just Married tabs before updating. Open calls will end.', 'Update', 'Later'],
  sv: ['Spara ditt arbete i alla Just Married-flikar före uppdateringen. Pågående samtal avslutas.', 'Uppdatera', 'Senare'],
  fr: ['Enregistrez votre travail dans tous les onglets Just Married avant la mise à jour. Les appels en cours seront interrompus.', 'Mettre à jour', 'Plus tard'],
  ar: ['احفظ عملك في كل علامات تبويب Just Married قبل التحديث. ستنتهي المكالمات الجارية.', 'تحديث', 'لاحقًا'],
};

export default function PWAUpdateNotification() {
  const { needRefresh: [available, setAvailable], updateServiceWorker } = useRegisterSW();
  if (!available) return null;
  const locale = navigator.language.split('-')[0];
  const language = locale === 'ar' || locale === 'fr' || locale === 'sv' ? locale : 'en';
  const [message, update, later] = messages[language];
  return (
    <Snackbar open anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}>
      <Alert severity="info" icon={false} dir={language === 'ar' ? 'rtl' : 'ltr'} lang={language}>
        {message}
        <div>
          <Button color="inherit" onClick={() => setAvailable(false)}>{later}</Button>
          <Button color="inherit" onClick={() => updateServiceWorker()}>{update}</Button>
        </div>
      </Alert>
    </Snackbar>
  );
}
