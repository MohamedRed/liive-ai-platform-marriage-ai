// This module runs before app initialization. Only the first signup page may
// consume the fragment. Never persist tokens across visits or account changes.
function readEntry() {
  const { pathname, hash, search } = window.location;
  if (pathname.endsWith('/auth/firebase/verify') && new URLSearchParams(search).has('email')) {
    window.history.replaceState(window.history.state, '', pathname);
    return;
  }
  if (!pathname.endsWith('/auth/firebase/sign-up') || !hash.startsWith('#ref=')) return;
  window.history.replaceState(window.history.state, '', pathname + search);
  return /^#ref=([a-f0-9]{48})$/.exec(hash)?.[1];
}

let code = readEntry();
export const entryCode = () => code;
export const discardEntry = () => { code = undefined; };
