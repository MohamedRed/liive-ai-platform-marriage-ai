# Native answer review

The Android and iOS counselor screens open Review for normal launches. The app offers English, Swedish, French and Arabic with right-to-left layout. The visual preview route can still show the voice design. A normal launch does not claim that the microphone or counselor is connected.

## Sandbox configuration

Both builds require the public Firebase client configuration for a dedicated sandbox. Supply `JM_SANDBOX_PROJECT` and `JM_SANDBOX_WEB_KEY` as environment variables for Gradle or as Xcode build settings for the generated iOS project. Only public client configuration belongs in these settings. Never supply administrative secrets, service accounts, payment credentials, participant data or provider tokens. The functions must be in the default us-central1 region.

Unconfigured builds offer no sign-in or save path. Local build and state tests need no configuration. A configured build uses Firebase email and password authentication, with HTTP redirects disabled. It sends the resulting ID token only to the project’s HTTPS callable endpoints. The session stays in the review screen’s memory. Signing out, leaving the screen or backgrounding the app clears it. An expired token requires signing in again.

## Contract

The server checks verified email, an active adult identity and the owner of the interview. `marriageFunctions-getReviewableAnswers` takes an empty object and returns only question identifiers, wording, answers and revisions. The owner can review a legacy answer before it is eligible for matching. No draft appears in a worker event.

Choosing a question opens a two-minute editable draft. Only **Confirm and save** prepares a call to `marriageFunctions-updateUserAnswers` with the source, expected revision, question ID, new text, request ID and explicit confirmation. The app requires a successful receipt with the same request ID. After an uncertain response it can repeat only the same submission or reload from the server. An intervening edit requires fresh review. Dismissing an unsent draft never writes. An already submitted call may complete even if the client disconnects.

Both state machines also encode a voice confirmation with a session ID, original question, section and proposal request ID. LiveKit agent authentication, incoming draft routing, room lifecycle and microphone access remain unwired on native. The state tests cover the payload, discard, expiry, duplicate taps, retries and late receipts. The local emulator exercises the actual server handlers. Neither test exercises a physical device or a live provider.
