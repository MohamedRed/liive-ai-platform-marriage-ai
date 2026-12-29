self.addEventListener('push', event => {
  let message;
  try {
    message = event.data?.json();
  } catch {
    return;
  }
  if (message?.data?.type !== 'account_update') return;
  event.waitUntil(self.registration.showNotification('Just Married', {
    tag: 'account-update',
    body: 'Open the app to review an update.',
  }));
});
