# Web package checks

The installed app uses the existing Just Married artwork from the native iOS app. The static manifest in `public/manifest.json` is the only install manifest. Chrome checks run against a temporary browser profile and local build artifacts. The check blocks remote requests and service worker registration in this profile. It does not install an app or demonstrate offline matching.

- Run `node scripts/registration-smoke/install.cjs` to check the manifest, icons, theme metadata and mobile zoom. The web workflow runs this before the browser smoke suite.
- Build the Vite package with synthetic Firebase configuration into an isolated output directory. Pass that directory as the argument to `node scripts/registration-smoke/install.cjs` to check the compiled entry, cache list and Chromium installability. The script uses Chrome unless `JM_CHROMIUM` selects a local binary.
- Run the full TypeScript check independently. A successful Vite bundle alone cannot establish a clean project build.

The app prompts before installing a new service worker and warns that reloading ends calls. Save changes in all open tabs before applying an update. The install worker excludes the separate notification worker and avoids routing Firebase helper requests through the application shell. The obsolete playground connection and URL-driven session presets have no active interview clients and are no longer mounted.

Check actual installation, upgrades across multiple tabs, interruptions, account switching and removal of historical service worker registrations on approved test devices before release. Authentication, matching, answers and supervision require connectivity.
