# Native answer review

Both apps open Profile. The Talk tab opens Review for normal launches. The app offers English, Swedish, French and Arabic with right-to-left layout. The Talk tab offers a separate voice interview on configured builds. The visual preview route has no voice transport.

## Sandbox configuration

Both builds require the public Firebase client configuration for a dedicated sandbox. Supply `JM_SANDBOX_PROJECT` and `JM_SANDBOX_WEB_KEY` as environment variables for Gradle or as Xcode build settings for the generated iOS project. Only public client configuration belongs in these settings. Never supply administrative secrets, service accounts, payment credentials, participant data or provider tokens. The functions must be in the default us-central1 region.

Unconfigured builds offer no sign-in or save path. Local build and state tests need no configuration. A configured build uses Firebase email and password authentication with HTTP redirects disabled. An optional [phone flow](../../docs/identity-verification.md#phone-signup-and-sign-in) uses the native Firebase Auth SDKs. It sends the resulting ID token only to the project’s HTTPS callable endpoints. The session stays in the review screen’s memory. Signing out, leaving the screen or backgrounding the app clears it. An expired token requires signing in again.

## Contract

The server checks verified email or phone contact, an active adult identity and the owner of the interview. `marriageFunctions-getReviewableAnswers` takes an empty object and returns only question identifiers, wording, answers and revisions. The owner can review a legacy answer before it is eligible for matching. No draft appears in a worker event.

Choosing a question opens a two-minute editable draft. Only **Confirm and save** prepares a call to `marriageFunctions-updateUserAnswers` with the source, expected revision, question ID, new text, request ID and explicit confirmation. The app requires a successful receipt with the same request ID. After an uncertain response it can repeat only the same submission or reload from the server. An intervening edit requires fresh review. Dismissing an unsent draft never writes. An already submitted call may complete even if the client disconnects.

## Voice sessions

Configure the additional public build setting `JM_VOICE_SANDBOX_HOST` with the exact lowercase sandbox LiveKit DNS name, without a scheme, port or path. An empty or invalid setting disables Talk. The apps pin the Swift and Android LiveKit SDK releases in their build definitions. Only the Android AudioSwitch dependency is resolved from JitPack.

The participant chooses a language and presses **Start voice interview** to request microphone permission. The client calls `marriageFunctions-startVoiceInterview` and accepts only a secure WebSocket URL on the configured host. Before publishing audio it checks the assigned room, the signed-in local identity and exactly one remote participant with LiveKit’s agent kind. It binds that agent’s identity and connection ID for the interview. Ending the call, leaving Talk, changing languages, backgrounding the app, losing the agent or reconnecting ends the session and clears unsubmitted text. The microphone stays on during review until the interview ends.

The agent can ask `verify_identity` with an empty object. The client verifies the caller and room before and after the session-bound status check. Only a current positive result can return `true`. No personal details or provider sessions are returned.

The agent calls `interview_profile` and `review_interview_answer` both read the current owner’s answers with the private session ID. The server verifies the identity proof, interview and expiry, and supplies a separate confirmed profile capped at 14,000 UTF-8 bytes. Only this profile string is returned for history requests. Each new proposal has a unique request ID and must agree with existing wording and section. One editable draft can be open at a time. An authenticated server receipt is required before the client tells the agent an answer was saved.

The Kotlin and Swift suites cover room and caller checks, malformed drafts, replay, discard, expiry, duplicate taps, retries and late receipts. Device permissions, audio routing, provider behavior and interruption timing still require a separately approved staging run.

## Shared account check

The [native account workflow](../../.github/workflows/native-contracts.yml) runs both clients against the same fictional account. The Android client goes first in one run and the iOS client goes first in the other. Both sign in and read the same snapshot before either can write.

1. The first client saves preferences, confirms an edited voice draft, repeats both requests after a simulated missing receipt, opts in and withdraws.
2. The second client attempts an outdated profile edit, preference edit and opt-in. All three must fail. It reloads, moves city and opens a new interview. The confirmed Swedish answer is available in its history. The unconfirmed speech is absent. It saves an Arabic profile edit and repeats that submission.
3. The original interview must lose its identity check, history and write access. Both clients must see the same new preferences and answer. Both prepare another edit. Revoking the identity evidence must block both reads and pending saves.
4. Firestore must contain two edit receipts and two matching events with corresponding IDs. No question, draft or answer text may appear in those events.

The same workflow runs the [four-account introduction check](../../docs/introductions.md#cross-platform-introduction-check) with separate sign-ins, invitations and approvals before exchanging supervised messages and requesting signed video grants.

The test compiles the Kotlin client for the JVM with Android JSON and intercepts HTTPS connections there. It compiles a temporary copy of the Swift client with a local URL protocol in its ephemeral session. The processes exchange requests through private pipes. The driver routes sign-in to the loopback Auth emulator, account calls to the exported Node handlers and video requests to the Python callable in a local Flask test client. Both backends read the same Firestore emulator. In-memory identity evidence and local room tickets require no provider connection. No room is joined. The check does not exercise the platform UI, Firebase callable HTTP gateway or device lifecycle.

On Linux use Node 22, Java 21, Swift 6, the built Node functions and an active Python 3.11 environment with [video dependencies](../../functions-python/requirements.txt) installed. The script fetches two checksum-pinned JVM test libraries from Maven Central. Run from the repository root.

```sh
native/android/gradlew --version
functions-nodejs/node_modules/.bin/firebase emulators:exec --only auth,firestore \
  --config firebase.registration.json --project demo-just-married \
  'bash native/scripts/check-emulator-clients.sh'
```

For an existing local Swift toolchain image, set `JM_SWIFT_IMAGE` to its tag. The container runs without networking and the command never pulls an image.
