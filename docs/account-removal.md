# Account removal in the isolated sandbox

Stopping matching keeps the account. Ending a wali relationship revokes that link. Deleting an account signs the owner out and begins separate, asynchronous cleanup.

## Signed-in web flow

The onboarding page shows **Delete my account** only when `VITE_JM_DELETION_SANDBOX_PROJECT` equals the configured Firebase project. Keep the setting absent outside the isolated sandbox. The dialog describes the consequences and retained records. Cancellation clears the acknowledgment. The permanent action requires a new explicit check and confirmation.

The browser calls `userFunctions-checkAccountRemoval` without arguments. It checks the authenticated project and the server’s `JM_IDENTITY_ENVIRONMENT=sandbox` configuration before using Firebase Auth’s owner-only deletion operation. The user must have signed in recently. No callable can delete a supplied account ID. The configuration check cannot guarantee that an event will reach the cleanup worker.

## Native Profile

The iOS and Android Profile screens offer account removal only when the separate build setting `JM_DELETION_SANDBOX_PROJECT` exactly matches the configured `JM_SANDBOX_PROJECT`. Leave it unset in all other builds. Use a dedicated sandbox with the Auth trigger installed and monitored. Device tests require separate approval.

The owner must open the removal screen, review the consequences and retained records, acknowledge the permanent action and explicitly confirm. Canceling, leaving Profile or backgrounding the app clears the acknowledgment. The same server preflight checks the environment. The app verifies the server project, the signed-in owner and the active screen before submitting only that owner’s ID token to Firebase Auth’s HTTPS `accounts:delete` endpoint. Firebase requires recent authentication. An already submitted deletion may complete after interruption. A missing receipt clears the session and requires a fresh sign-in to check the outcome. The client never automatically retries a deletion.

## Cleanup and retries

The existing Auth deletion trigger, `userFunctions-deleteRegistrationReceipt`, retains its deployed name. Outside the pilot it handles only the original referral receipt. In the isolated sandbox the first transaction performs the following work.

- Replace the profile with a deletion flag and revocation timestamp. This also prevents a delayed registration trigger or profile edit from restoring the account. The account ID remains the document key.
- Remove the participant’s answers, answer change timestamp, settings, active verification and status, role document, outgoing invitation, interview authorization, owner match list, next question, stored summary and referral receipt. Aggregate attribution counts stay unchanged.
- Remove the owner’s refresh queue, evidence pointer and active vector manifest. Advance the catalog revision when removing a manifest. The changed profile and identity versions invalidate stale proposals, contact grants and undelivered notifications. The [video relay](introductions.md) can still have a short outstanding authorization.

Only a matching, active ledger owned by the deleted account can be retired. Retiring it schedules the existing cleanup worker after the 15-minute grace period. It does not call the vector provider during account removal. An absent, malformed or differently owned ledger raises a generic operational diagnostic and is left alone for investigation. Repeated delivery does not rotate the catalog a second time.

Later transactions revoke active links, invalidate matching for affected participants, remove claimed invitations and delete owned session bindings, answer edit receipts, retired preference revision markers and matching outbox records in pages. Cleanup recursively deletes all score generations under the owner’s evidence document, including subcollections without a parent document. The adaptive worker rechecks the claim and source in the transaction that stages evidence. Late wakeups and claims reject a deletion marker. A replay resumes cleanup even if the profile is already a tombstone. If a wali leaves or deletes their account while the participant’s cleanup is still revoking links, the revocation transaction checks each linked profile before requesting a refresh. It can revoke the link without recreating work for a deleted or missing participant. Signing out of Auth and processing the deletion event are separate operations. Monitor delivery failures and the time between them. Firebase bulk account deletion does not emit individual Auth deletion events.

## Boundaries

This is not complete erasure. Separate review is needed for shared chat, mutual decisions, safety reports, blocks, audit history, scores or references under other participants, historical embeddings, external providers, backups and retention periods. Do not reuse account IDs. Never use sandbox cleanup as assurance that external copies were removed.

The local smoke suite creates fictional pairs with four verified roles and current contact permissions. It exercises browser cancellation, missing server configuration, owner confirmation, participant and wali deletion, removal across page boundaries, stale authorization, repeated delivery and late creation and verification events. It uses loopback Auth and Firestore emulators and invokes the exported trigger with the deleted fixture after local Auth deletion. The wali fixture uses the native REST request shape and checks the Auth receipt and isolation from the other participant. Swift and Kotlin tests cover the project and owner checks. Deployed delivery, external erasure and end-to-end removal on devices remain unverified.
