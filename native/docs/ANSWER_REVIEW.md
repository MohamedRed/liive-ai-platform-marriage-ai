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

The Kotlin and Swift suites cover room and caller checks, malformed drafts, replay, discard, expiry, duplicate taps, retries and late receipts. The Firebase emulator exercises the actual server handlers. Device permissions, audio routing, provider behavior and interruption timing still require a separately approved staging run.
