# Just Married referrals

The public web entry is `/auth/firebase/sign-up`. All participants use the same registration path. Referrals grant no access to participant data and carry no weight in matching. An invitation is never required. Configured Android and iOS builds recognize the same signup path on their approved host.

## Issue and retire a link

Use a trusted operator environment with the intended Firebase project explicitly selected. Build functions first. The script creates one server-only campaign in Firestore. The following example targets only the local emulator.

```sh
npm --prefix functions-nodejs run build
FIRESTORE_EMULATOR_HOST=127.0.0.1:8876 node functions-nodejs/scripts/issue-referral.cjs \
  demo-just-married http://127.0.0.1:3000 student-association 2030-01-01T00:00:00Z
```

Choose one channel from `student-association`, `marriage-group`, `matchmaker`, `imam`, `mosque`, `creator`, `personal` or `social`. Use an HTTPS Just Married base URL outside the emulator. Record the returned campaign ID internally. Only the URL should be shared, with the organiser's permission. Avoid URL shorteners and external trackers.

The ID is the SHA-256 digest of a random 192-bit token. The campaign holds only channel, expiry, enabled state and a total. Set `enabled` to false on the campaign document to retire it early. Never publish campaign totals, especially for small groups. There is no partner API. A link can be forwarded and does not establish membership.

## Native signup links

The default build does not claim a signup domain. For a separately approved sandbox set `JM_REFERRAL_HOST` to the exact lowercase DNS host, without a scheme, path or port. The native handler accepts only the HTTPS path `/auth/firebase/sign-up` followed by `#ref=` and the 48 lowercase hexadecimal characters from the link issuer. Links served under a different base path cannot be attributed by these builds.

- Android includes the verified App Link intent filter only when Gradle receives the host. Before signing, review the application ID, signing certificate and the host’s `/.well-known/assetlinks.json` association.
- For a signed iOS build with Associated Domains enabled, supply the host as an Xcode build setting and use `CODE_SIGN_ENTITLEMENTS=Referral.entitlements`. The team and bundle ID must match the host’s `/.well-known/apple-app-site-association` for this path. The Profile screen handles universal links. A link cannot change the role or account of a signed-in user.

A valid entry opens email signup and offers an unchecked, optional counter. For email signup, only a newly created account that selected it sends the code after profile setup and the verification email request. If the user switches to phone entry, the choice starts unchecked again. Counting requires consent and a new account confirmed by the Firebase result. An unsuccessful count has no effect on registration. The app clears the entry on exit, backgrounding or changing to sign-in. The app does not store the code in the profile, local preferences, analytics or the interview. It cannot remove links from the browser or OS history.

### Hosting associations

The [participant Hosting check](web-package.md#participant-hosting-build) can stage both public association documents in its temporary package. Leave all four variables unset to omit them. For a reviewed sandbox, provide all four together.

| Variable | Required value |
| --- | --- |
| `JM_REFERRAL_HOST` | Exact DNS name used by both clients. Check that the selected default Hosting site serves this name. |
| `JM_REFERRAL_PROJECT` | Project ID of that site, also selected by the release command. |
| `JM_IOS_APP_ID_PREFIX` | Ten uppercase letters or digits before the bundle ID in the signed application identifier. Verify the actual prefix, which can differ from the team ID. |
| `JM_ANDROID_SIGNING_SHA256` | SHA-256 fingerprint of the installed app's signing certificate, in 32 colon-separated uppercase hex pairs. For Play App Signing check the app signing certificate. |

Use only the public identifiers. The package pins the two native application IDs and the exact iOS signup path. Android restricts the path in its intent filter. Hosting serves both files as JSON with automatic association generation disabled. The deployment script rejects partial configuration, unrelated default sites, symlinks and hidden build artifacts. The web service worker excludes the association paths.

CI exercises the package check with fictional identifiers. No association files have been published. A custom domain mapping cannot be established from local configuration. Before any authorized release verify every domain on the site, the installed signatures and the two public responses over HTTPS without redirects. Verify OS delivery of the fragment on signed devices and confirm that unrelated links never enroll anyone.

## Registration contract

- The app removes the URL fragment before Firebase initialization. The participant bundle does not initialize Firebase Analytics. A valid format shows an unchecked choice. No cookies, local storage or profile fields carry the token.
- Only a consenting new signup sends `{code, consent: true}` to `userFunctions-recordReferral`. The function derives the UID and creation time from Firebase, rejects anonymous calls and accepts attribution only during the first 15 minutes. A missing, malformed, expired, retired or unavailable campaign cannot prevent account creation.
- A Firestore transaction updates the aggregate and creates a separate deduplication receipt keyed by a hash of the UID. It stores only a boolean. The auth deletion trigger removes the receipt. This is pseudonymous operational data. Do not log requests, infer affiliation or use the receipt to select candidates.
- Counts reflect optional registration attribution. They do not measure verified users, matches or marriages. Direct and declined registrations are indistinguishable in campaign statistics. A report of mutually eligible pairs must come from the matching system separately.

## Matching participation

Signed-in participants can open **Matching preferences** from the web account menu or **Settings** on the configured native apps. The native screen signs in separately with email and password or [sandbox phone entry](identity-verification.md#phone-signup-and-sign-in). It clears its session when the app enters the background or the participant leaves the screen. Reading and withdrawing consent do not depend on holding current identity evidence.

The owner-only `userFunctions-getNetworkParticipation` callable takes an empty object and returns only the current choice and revision. Opt-in through `userFunctions-setNetworkParticipation` requires `enabled: true`, consent version `unified-network-v1` and the revision the participant reviewed as `expectedRevision` (null before the first change). Withdrawal requires only `enabled: false`. The server atomically changes the revision and queues a matching refresh. A delayed opt-in cannot reverse a subsequent withdrawal. Repeating an identical current choice queues no additional work. Registration and attribution cannot set this choice.

The adaptive worker requires this version of consent on both sides. It queries the canonical verified relationship by participant and status, rejects multiple active records, and checks the participant and wali identity documents. Changes to the relationship or either verification invalidate a pending result. Existing accounts must opt in themselves. Never backfill consent. The legacy pipeline is not approved for this network.

The sandbox requires [verified adult evidence](identity-verification.md) for the participant and wali. Profile ages, return URL parameters and legacy status flags cannot grant eligibility. Withdrawal stops new matching and invalidates the eligibility evidence for [introductions and supervised contact](introductions.md). The emulator checks delivery suppression. Active device interruption still needs staging evidence.

## Offline verification

Run the registration smoke workflow with the demo project only. It uses Chromium, the real registration component, Firebase Authentication and Firestore emulators, and a loopback adapter that verifies the emulator ID token before invoking the built callable handlers. The cross-language check creates synthetic wali relationships and processes signed fixture events through the identity service. It exercises the actual adaptive source query, revoked wali identity and withdrawal against the same documents. It exercises no deployed endpoints, social OAuth, real SMS, email delivery or paid providers.

```sh
python3 -m pip install 'google-cloud-firestore==2.34.3'
npm --prefix scripts/registration-smoke ci --ignore-scripts
npm --prefix functions-nodejs install --legacy-peer-deps --ignore-scripts
npm --prefix functions-nodejs run build
scripts/registration-smoke/node_modules/.bin/tsc -p scripts/registration-smoke/tsconfig.json
functions-nodejs/node_modules/.bin/firebase emulators:exec --only auth,firestore \
  --config firebase.registration.json --project demo-just-married \
  'node functions-nodejs/scripts/registration-emulator.cjs && node scripts/registration-smoke/check.cjs'
```
