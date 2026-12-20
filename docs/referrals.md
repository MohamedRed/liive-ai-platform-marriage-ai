# Just Married referrals

The public web entry is `/auth/firebase/sign-up`. All participants use the same registration path. Referrals grant no access to participant data and carry no weight in matching. An invitation is never required. Native deep links remain future work.

## Issue and retire a link

Use a trusted operator environment with the intended Firebase project explicitly selected. Build functions first. The script creates one server-only campaign in Firestore. The following example targets only the local emulator.

```sh
npm --prefix functions-nodejs run build
FIRESTORE_EMULATOR_HOST=127.0.0.1:8876 node functions-nodejs/scripts/issue-referral.cjs \
  demo-just-married http://127.0.0.1:3000 student-association 2030-01-01T00:00:00Z
```

Choose one channel from `student-association`, `marriage-group`, `matchmaker`, `imam`, `mosque`, `creator`, `personal` or `social`. Use an HTTPS Just Married base URL outside the emulator. Record the returned campaign ID internally. Only the URL should be shared, with the organiser's permission. Avoid URL shorteners and external trackers.

The ID is the SHA-256 digest of a random 192-bit token. The campaign holds only channel, expiry, enabled state and a total. Set `enabled` to false on the campaign document to retire it early. Never publish campaign totals, especially for small groups. There is no partner API. A link can be forwarded and does not establish membership.

## Registration contract

- The app removes the URL fragment before initialising analytics. A valid format shows an unchecked choice. No cookies, local storage or profile fields carry the token.
- Only a consenting new signup sends `{code, consent: true}` to `userFunctions-recordReferral`. The function derives the UID and creation time from Firebase, rejects anonymous calls and accepts attribution only during the first 15 minutes. A missing, malformed, expired, retired or unavailable campaign cannot prevent account creation.
- A Firestore transaction updates the aggregate and creates a separate deduplication receipt keyed by a hash of the UID. It stores only a boolean. The auth deletion trigger removes the receipt. This is pseudonymous operational data. Do not log requests, infer affiliation or use the receipt to select candidates.
- Counts reflect optional registration attribution. They do not measure verified users, matches or marriages. Direct and declined registrations are indistinguishable in campaign statistics. A report of mutually eligible pairs must come from the matching system separately.

## Matching participation

Signed-in participants can open **Matching preferences** from the account menu. The authenticated participation callable accepts an explicit opt-in for `unified-network-v1` or an unconditional opt-out. It writes the choice and a fresh refresh request together, invalidating stale work. Repeated identical choices are idempotent. Registration and attribution cannot set this choice.

The adaptive worker requires this version of consent on both sides. It queries the canonical verified relationship by participant and status, rejects multiple active records, and checks the participant and wali identity documents. Changes to the relationship or either verification invalidate a pending result. Existing accounts must opt in themselves. Never backfill consent. The legacy pipeline is not approved for this network.

The sandbox requires [verified adult evidence](identity-verification.md) for the participant and wali. Profile ages, return URL parameters and legacy status flags cannot grant eligibility. Withdrawal stops new adaptive matching. Revocation of already issued contact, video and notification rights is separate P0 work.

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
