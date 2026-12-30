# Just Married identity verification

## Scope

This slice covers web and native onboarding in the adaptive sandbox. The backend can also verify an existing wali account bound by the server to `WALI_INFO/{uid}`. A verified wali identity and a verified relationship are separate requirements. Verification never opts anyone into matching, confirms a relationship or approves an introduction.

## Data and authority

1. A signed-in participant explicitly starts or resumes verification at `/dashboard/onboarding`. The callable accepts an empty object. Firebase supplies the authenticated subject and server records determine their role. Stripe hosts the document and selfie checks.
2. The server binds the session to the subject and role before releasing the hosted link. Repeated starts for the same revision use one idempotency key. A delayed response must still match the active account and role. Before returning an existing link, the transaction checks its session owner and open state. A resume also requires the same proof revision. Redaction, account deletion, reassignment or a newer proof during retrieval blocks the stale response. The return URL supplies no evidence.
3. The webhook authenticates the raw request, resolves the active session and retrieves the latest result from Stripe. Only a verified document with a valid expanded birth date can establish adult status. The birthday boundary uses UTC. A leap-day birthday advances on 1 March in a non-leap year.
4. The private `ID_VERIFICATIONS` document contains session-bound age in completed years and the check time for adults. The service discards the birth date and does not store names from the document, ID images or hosted URLs. `ID_SESSION_OWNERS` resolves signed events even when redaction has stripped the subject. Superseded and redacted bindings are removed. Owners can read only the status, role and verification expiry projection at `IDENTITY_STATUS/{uid}`. Firestore rules deny the entire read if the server accidentally includes private fields, an unknown role or status, or a malformed expiry. A legacy verification without an expiry prompts a fresh check. When a current adult resumes verification, the server can repair the projection from the existing proof without changing the verification date or extending its validity.
5. A transaction writes the result and projection and invalidates affected opted-in matching work. The adaptive worker checks both identities again. Missing, underage, inconsistent, redacted and legacy proofs fail closed. Existing accounts must verify again. The [pilot preference contract](partner-preferences.md) bounds the age used in matching. Both roles need current evidence. The web account guard, interview token and confirmed answer transaction reject expired verification. A participant can start a new session after expiry. Duplicate verified events never extend the evidence window.

The voice assistant can ask for a yes or no answer during an interview. Web, Android and iOS check the room agent and signed-in participant before and after the read. The server checks the active interview, current adult evidence and status projection. The agent receives only a yes or no answer. The response cannot authorize matching or contact. It never starts verification or leaves the room.

## Web account access

The web sign-in, password reset and verification screens use the same languages as signup. The selected language can travel in a link. Password reset requests stay on the form page, clear the address on completion and show the same message for known and unknown addresses. Sign-in errors and registration conflicts do not identify a registered address in the interface. Check provider-side email enumeration protection, abuse limits and actual delivery separately. An unverified email sign-in closes its Firebase session.

The protected view hides when authentication is lost or the server status is unavailable. It checks the current verification expiry on live updates, a timer, page restoration and tab visibility changes. A separate server check still applies to protected actions.

## Native email registration

In a [configured native sandbox](../native/docs/ANSWER_REVIEW.md), Profile supports Firebase email signup and sign-in. Profile setup sends only the name and display name. If setup fails after signup, the same signed-in session can retry that step. Email verification can be resent. Follow the email link and sign in again for a fresh token.

`identityVerificationFunctions-getIdentityStatus` accepts only an empty object from a signed-in owner. It checks contact verification, resolves the role and reads the bound evidence in a transaction. Its only output is a status. The status display grants no permissions. Checking it never starts a provider session. A separate explicit action starts or resumes verification and only opens hosted HTTPS links on `verify.stripe.com`. Sign in again on return to read current evidence. Clearing the tab or backgrounding the app clears the in-memory Profile session.

Native phone delivery and [signed referral routing](referrals.md#native-signup-links) still need device checks. The native clients and simulated backend have separate tests. Email delivery, hosted verification, return navigation and device behavior require an approved sandbox run.

## Phone signup and sign-in

Enable the web phone entry only in the intended sandbox build with `VITE_JM_PHONE_AUTH=sandbox`. The same form handles returning users and new numbers. It requests an international phone number and sends a code only after an explicit action. Firebase Auth handles the challenge. A verified phone session requires the signed Firebase phone provider and phone claim. A client-supplied phone number never grants access. The server initializes missing registration records idempotently. Registration does not copy the phone number into the matching profile.

The Android and iOS phone controls require `JM_PHONE_SANDBOX_PROJECT` to match `JM_SANDBOX_PROJECT` and a platform-specific public `JM_PHONE_APP_ID` for that same isolated Firebase project. Turn them off by leaving the phone settings empty. Do not connect a live project or enable real SMS for automated tests. Use Firebase’s approved fictional test numbers for a separately authorized device run. The native controls use the configured Firebase Auth service.

Phone entry is available in Profile, Talk, Matches, Wali and Settings. A new number may create an account from any of those screens. The user requests the challenge and confirms sign-in. Android can also offer explicit confirmation when Firebase verifies the number automatically. A challenge is kept in memory for up to five minutes. The app signs out the named Firebase Auth instance after fetching the ID token. The SDK can persist authentication state during that exchange. Check sign-out, interruptions and storage after process termination on devices.

For Android, register the package and signing fingerprints in the sandbox and check Play Integrity and the Firebase challenge return path. For iOS, check the app ID and the URL scheme in the signed bundle. The app requires the exact Firebase scheme formed from `app-` and the Google app ID with colons replaced by dashes. Check app verification, silent notifications and the Firebase challenge on devices. Configuration checks and offline builds do not establish delivery or abuse resistance.

A successful challenge establishes control of the number. Identity verification, relationship confirmation and matching consent are separate. Optional referral attribution uses the new-account flag and the existing one-time receipt. A returning phone sign-in cannot trigger a new signup count through the form.

The browser smoke bundle connects to a loopback Auth emulator and uses fictional numbers. It exercises a rejected code, a corrected code, a returning session, referral choices and access before and after separate identity verification. No real SMS was sent. The normal web bundle uses Firebase reCAPTCHA. Provider settings, SMS pricing, abuse controls, accessibility and real-device behavior need separate review before enabling delivery.

## Validation and configuration

The web integration smoke workflow uses loopback Auth and Firestore emulators, an in-memory provider, Stripe SDK test signatures, real Firestore rules and the adaptive worker. The [delayed response checks](../scripts/registration-smoke/identity-races.cjs) change the local records during retrieval and verify the newer state survives. The workflow covers desktop, mobile and RTL layouts, protected navigation, mismatched subjects, concurrent starts, missing dates, forged return parameters, replay, redaction and withdrawal. An in-memory room exercises the voice status handler, including other callers, mismatched accounts and cleanup. These tests do not open a microphone or call LiveKit or Stripe.

For a separately approved sandbox run, isolate test data and configure the following before deployment.

- Bind a test-only restricted key in `STRIPE_IDENTITY_RESTRICTED_SANDBOX`. Grant the required Identity session operations and access to [verified date of birth](https://docs.stripe.com/identity/access-verification-results). Verify the permission window and retry behavior.
- Set `JM_IDENTITY_RETURN_URL` to the absolute HTTPS application URL ending in `/dashboard/onboarding`. Configure the sandbox Identity session events, including redaction, on `identityVerificationFunctions-stripeIdentityWebhook`. Bind its signing secret in `STRIPE_IDENTITY_WEBHOOK_SANDBOX1`.
- Set `JM_IDENTITY_ENVIRONMENT=sandbox` on the isolated matching workers and the Node functions that serve proposals, review and supervised chat. Unconfigured services reject sandbox identities. No live mode is enabled.

The [wali invitation flow](wali-invitations.md) uses separate identity checks and mutual relationship attestation in the sandbox. Live phone checks, native parity, production key separation, retention policy, live revocation checks and external provider evidence remain open. See [account removal](account-removal.md) for the distinction between revocation, local cleanup and external erasure. Do not use sandbox evidence to authorize real introductions.
