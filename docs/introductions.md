# Introductions in the isolated sandbox

The ranking worker proposes a pair. Only the decision service can record acceptance, wali review or withdrawal. Direct clients cannot read or write ranking documents, decisions, exclusions, notification records or supervised messages. Configure the matching workers and the Node service with the same sandbox identity environment. Never copy a legacy acceptance into the new ledger. Regenerate proposals using the current worker.

## Evidence and consent

Each ranked row contains a stamp for each person. Python and Node use the same compact UTF-8 JSON and Firestore microsecond timestamps. The stamp binds the participant ID, Q&A, profile, identity verification, canonical relationship, wali identity, age window and wali account. Both people and their two walis must be distinct. Each wali must have an active registered profile with the same owner as the wali record and adult verification. A surviving role or relationship alone cannot authorize an introduction. Video admission checks the same account owners and rejects malformed approval or notification lists. The pair revision combines both stamps in sorted order. This revision identifies the evidence, never authorizes a call by itself.

Every current decision must identify exactly the same two participants and two walis. Each response must be a distinct entry from the correct role. A wali approval is valid only after mutual acceptance. Malformed decisions are excluded from participant and wali views and cannot authorize contact or delivery.

A refresh can reorder or drop a row without losing a current acceptance. A dropped row has no current score. Changing the evidence requires a fresh proposal and new decisions. A block, withdrawal, expiry or revocation prevents use of a previously accepted introduction. Declining, unmatching or a wali declining permanently excludes the pair in either direction. An exclusion is checked independently of the stamp so it does not affect unrelated introductions.

## Blocking and reporting

Participants on web, Android and iOS can choose **Block this person** and then confirm a block alone or **Block and report**. Cancelling does neither. A block applies to the person even if the proposal has changed. The server records a permanent pair exclusion and refreshes the active participant’s matches without changing other introduction revisions. It honours historical blocks in both directions.

The second choice also opens one pending safety concern for moderators in the same transaction. It identifies both parties without attaching messages or interview answers. Retrying the request cannot create a second report or reopen a reviewed report. Standalone reports can carry a description and a request key. Reusing that key with different content is rejected. Direct database access to reports and blocks is denied. Moderator access, response procedures and retention need review before real use.

## Native review

Normal Android and iOS launches use the configured sandbox in the Matches and Wali tabs. The visual preview routes retain the sample cards. Users sign in on the relevant tab. Leaving it or backgrounding the app clears the session. Participants see the number of confirmed answers separately from any compatibility estimate. The interface uses a short reference to distinguish introductions and never displays raw account IDs.

Matches lets the participant accept, decline, withdraw or block. Wali shows only mutual cases the server authorizes for the signed-in reviewer. A wali can approve, decline or withdraw their approval. Ending a proposal or blocking someone requires a second tap after reviewing the consequences. The server rechecks the full revision when recording decisions. Blocking targets a person independently of the ranking revision. Each successful action reloads current state. After a minute the screen clears the results and requires a refresh. Errors hide the previous results. Both apps provide [supervised messages](#supervised-messages) and optional [sandbox video](#supervised-video).

## Signed-in calls

Use the Firebase callable prefix `marriageFunctions-`. The service derives the caller from authentication.

- `getMatchOverview` returns current proposals and the caller’s current accepted pairs. The optional numerical compatibility estimate is on a 0–100 scale. `getMatchSummary` counts confirmed answers separately. Neither call discloses interview content or another person’s one-sided decision.
- `acceptMatch`, `declineMatch` and `unmatch` require `matchedUserId` and `revision`. Acceptance checks the caller’s proposal. Unmatch can revoke a recorded acceptance during a pause. The caller can opt out of their wali’s notification with `notifyWali: false`. Both approvals are always required.
- `getWaliReviews` returns only the caller’s verified assignments after mutual acceptance. `reviewIntroduction` requires the assigned `userId`, `matchedUserId`, `revision` and boolean `approve`.
- `sendSupervisedChatMessage` checks both acceptances and both approvals in the write transaction. A retry with the same `idempotencyKey` returns the original receipt. `getSupervisedChatMessages` checks the same evidence. A wali passes the assigned participant as `userId` and has read access only. Messages are scoped to one pair revision.

## Supervised messages

On web, Android and iOS choose **Open messages** on an approved introduction. Both participants can write. The two assigned walis have read-only access. The server checks current approvals, identity, matching consent, exclusions, relationships and the precise introduction revision in every transaction. No message is delivered between revisions. This is an asynchronous shared conversation. It does not imply a wali is online or has read a message.

The read and send calls require the matched participant’s ID and the displayed revision. Reads return the most recent 50 messages by default in chronological order. Each row has an opaque reference, plain text and a flag indicating whether it came from the participant on the reader’s side. Sending requires a nonblank message of up to 2,000 UTF-16 units and a fresh UUID. A retry must use the same UUID and text. A lost response may mean that a message was delivered. The clients allow an explicit retry while retaining the request in memory. The audit record contains neither the message nor the supplied retry key.

Refresh to check for new messages. A failed read hides previous results. The clients expire displayed messages after one minute and clear the conversation on exit or backgrounding. An authorization change prevents further reads and writes but cannot recall text that was already displayed. Shared messages and audit retention still need policy review before live use.

## Wali notification settings

The web Settings dialog and the verified wali onboarding page expose review alert controls when `VITE_JM_ALERTS_SANDBOX_PROJECT` matches the actual Firebase project. The server requires the sandbox environment. New accounts start with notifications off. Only the explicit enable button requests browser permission and registers the scoped worker. A verified email or phone session is required for registration. A generic message can be visible on the lock screen. Use only a private device. The worker ignores arbitrary titles, bodies and actions. The old application-wide messaging worker and automatic Analytics initialization have been removed.

The owner reads status through `marriageFunctions-getReviewAlerts` and changes it through `marriageFunctions-setReviewAlerts`. Each change checks the current settings revision. The server keeps one delivery device per account, rejects tokens already associated with another owner, and removes the token and schedule on opt-out. The returned projection omits the token. A notification already handed to the provider cannot be recalled. Browser permission is separate and may remain granted after opt-out.

Android and iOS Settings can read review alert status and disable alerts for the whole account. The action checks the revision and rereads the setting after the server acknowledges it. No device identifier or token is returned. Native push enrollment and delivery still need platform configuration and separate device verification.

Delivery windows use Stockholm time, including daylight saving transitions. The start hour is inclusive and the end hour exclusive. A window spanning midnight belongs to the weekday it starts on. With no windows selected, all times are allowed. A delivery attempt outside the selected hours is skipped. This setting does not affect in-app review.

The signed-in owner can change `notification.preferences.enabled` and `notification.preferences.matchAccepted` through `userFunctions-updateUserSettings`. The endpoint accepts only notification preferences. Device registration requires a verified sign-in method and matching account and settings ownership. Registering a device preserves an existing opt-out. Binding a device token to its actual installation still requires provider evidence in staging.

The delivery worker requires the assigned wali’s settings record, a registered enabled device and enabled notifications. Missing or malformed permission flags and a disabled review preference prevent a send. The worker claims a pending notification by document version and verifies that the settings version, assignment and decision are still current before sending a generic account update. An expired lease permits recovery. External delivery cannot be made atomic with Firestore and a crash after sending may cause a duplicate. No live delivery was exercised. Before enabling any provider, verify installation ownership, token rotation, sign-out and device reuse, removal of historical browser registrations, and lock-screen privacy on signed builds. The browser test replaces browser permission and messaging with in-memory fixtures. It checks explicit choice, denial, duplicate device rejection, withdrawal, stale requests and all four languages.

The local registration smoke suite uses synthetic accounts, the Auth and Firestore emulators, a Python ranking fixture and the real Node handlers. It tests concurrent retries, independent approvals, refreshes, stale actions, permission checks, withdrawal, blocking and suppression. It does not establish continuous supervision of live video or production readiness.

## Supervised video

Video is disabled by default. The web app shows the join option for a current approved introduction when built with `VITE_JM_SUPERVISED_VIDEO=sandbox`. The signed-in caller must choose to join. The Firebase Python callable `livekitToken` accepts only the revision. It checks the current decision, both relationships, account and evidence versions, expiry and exclusions in a read-only transaction. Each of the four people receives a 60-second join grant for a different room. The grant permits camera and microphone publishing and forbids data publishing. The join expiry alone cannot end an ongoing session.

For native sandbox builds, set `JM_VIDEO_SANDBOX_HOST` to the exact lowercase LiveKit DNS hostname for the isolated project. Leave it empty to disable the join action. Only configured Android builds request the camera permission in their manifest. The iOS project includes both usage descriptions. Both clients require a separate join action before asking for access. They verify the host, revision, role, room and signed-in seat. Only the dispatched agent in the first room and the named relay in the other rooms can participate. Changing the relay connection ends the session.

All three clients wait for the other three microphone and camera tracks in their isolated room before subscribing. The web client rechecks the same role, relay connection and track set as the native clients. They close the connection on an interruption, app backgrounding, an unexpected role or a missing active stream. Calls time out after two minutes waiting or fifteen minutes connected. The SDK checks and simulator build cannot verify device permissions or live delivery.

The first participant’s room dispatches the separate `jm-supervised-bridge` worker. Only this worker can forward media between rooms. Before it sends frames, all four seats must be active with one unmuted camera and microphone each. Each outgoing track must get its first subscription in all three destination rooms. A muted or missing source, disconnection or unexpected occupant ends forwarding. Sessions end after 15 minutes. The initial subscription confirms only that the SDK subscribed. It cannot prove ongoing playback or attention. The worker checks Firestore again after each two-second interval. Each authorization lasts at most five seconds from the start of the check. A timeout or denial ends forwarding. Waiting web clients leave after two minutes. Hiding the page, signing out or losing the connection also ends the web session.

An active endpoint proves connectivity only. It cannot establish human attention. In-flight frames, SDK detection delays and the authorization interval can delay the effect of a disconnect or revocation. The relay processes unencrypted frames in memory without recording. It requires a trusted host, access to the same Firestore project and a capacity and privacy review before any real use.

For separately approved staging, use the same isolated LiveKit project for the callable and worker. Both require `JM_SUPERVISED_VIDEO=sandbox` and `JM_IDENTITY_ENVIRONMENT=sandbox`. Supply the LiveKit API key and secret through each service’s secret manager. The callable uses `LIVEKIT_WEBSOCKET_URL` and the worker uses `LIVEKIT_URL`. Build the worker separately from `functions-python/requirements-bridge.txt` and run `video_bridge.py start`. The Firebase package excludes the worker. No worker or infrastructure was deployed.

Run `check_bridge.py` in the worker environment for synthetic SDK tests. They exercise signed grants, role isolation and frame suppression. Staging still needs to verify dispatch, device permissions, actual audio and video, network interruptions, revocation latency, room teardown and retry behavior with all four clients.
