# Web package checks

At `/` the same signup page serves direct visitors and people launching the installed app. Only the dedicated signup route consumes referral fragments. A verified participant opens the interview and account controls at `/dashboard/assistant`. Identity checks and wali access use `/dashboard/onboarding`. Participant screens are independent of the legacy dashboard navigation. The language selector carries only the locale between participant pages. Users can sign out from the interview, onboarding or participation page.

The installed app uses the existing Just Married artwork from the native iOS app. The static manifest in `public/manifest.json` is the only install manifest. Chrome checks run against a temporary browser profile and local build artifacts. The check blocks remote requests and service worker registration in this profile. It does not install an app or demonstrate offline matching.

- Run `node scripts/registration-smoke/install.cjs` to check the manifest, icons, theme metadata and mobile zoom. The web workflow runs this before the browser smoke suite.
- Build the Vite package with synthetic Firebase configuration into an isolated output directory. Pass that directory as the argument to `node scripts/registration-smoke/install.cjs` to check the compiled entry, signup, sign-in, reset navigation, cache list and Chromium installability. The script uses Chrome unless `JM_CHROMIUM` selects a local binary.
- Run the full TypeScript check independently. A successful Vite bundle alone cannot establish a clean project build.

## Compiled account journey

With the root web dependencies, browser smoke dependencies and built Node functions available, run this from the repository root. Use a separate, local demo project with the ports from `firebase.registration.json`.

```sh
functions-nodejs/node_modules/.bin/firebase emulators:exec --only auth,firestore \
  --config firebase.registration.json --project demo-just-married \
  'node scripts/registration-smoke/compiled-account.cjs'
```

This check compiles the regular application routes and LiveKit controls into a temporary directory. A test-only Vite transform connects Firebase to the loopback emulators and synthetic callable handlers. The browser blocks external requests and does not connect to a room. It checks Arabic sign-in, the five participant panels in all four languages, matching preferences, identity navigation and sign-out. The smaller web CI bundle separately exercises confirmed answer edits, stale revisions and dismissal. Neither check demonstrates real delivery or device permissions.

## Updates and device checks

The app prompts before installing a new service worker and warns that reloading ends calls. Save changes in all open tabs before applying an update. The install worker excludes the separate notification worker and avoids routing Firebase helper requests through the application shell. The obsolete playground connection and URL-driven session presets have no active interview clients and are no longer mounted.

Check actual installation, upgrades across multiple tabs, interruptions, account switching and removal of historical service worker registrations on approved test devices before release. Authentication, matching, answers and supervision require connectivity.
