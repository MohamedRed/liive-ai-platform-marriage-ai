# Account removal in the isolated sandbox

Stopping matching keeps the account. Ending a wali relationship revokes that link. Deleting an account signs the owner out and begins separate, asynchronous cleanup.

## Signed-in web flow

The onboarding page shows **Delete my account** only when `VITE_JM_DELETION_SANDBOX_PROJECT` equals the configured Firebase project. Keep the setting absent outside the isolated sandbox. The dialog describes the consequences and retained records. Cancellation clears the acknowledgment. The permanent action requires a new explicit check and confirmation.

The browser calls `userFunctions-checkAccountRemoval` without arguments. It checks the authenticated project and the server’s `JM_IDENTITY_ENVIRONMENT=sandbox` configuration before using Firebase Auth’s owner-only deletion operation. The user must have signed in recently. No callable can delete a supplied account ID. The configuration check cannot guarantee that an event will reach the cleanup worker.

## Cleanup and retries

The existing Auth deletion trigger, `userFunctions-deleteRegistrationReceipt`, retains its deployed name. Outside the pilot it handles only the original referral receipt. In the isolated sandbox the first transaction performs the following work.

- Replace the profile with a deletion flag and revocation timestamp. This also prevents a delayed registration trigger or profile edit from restoring the account. The account ID remains the document key.
- Remove the participant’s answers, settings, active verification and status, role document, outgoing invitation, interview authorization, owner match list, next question, stored summary and referral receipt. Aggregate attribution counts stay unchanged.
- Invalidate matching work. The changed profile and identity versions invalidate stale proposals, contact grants and undelivered notifications. The [video relay](introductions.md) can still have a short outstanding authorization.

Later transactions revoke active links, invalidate matching for affected participants, remove claimed invitations and delete owned session bindings, answer edit receipts and matching outbox records in pages. A replay resumes this work. Signing out of Auth and processing the deletion event are separate operations. Monitor delivery failures and the time between them. Firebase bulk account deletion does not emit individual Auth deletion events.

## Boundaries

This is not complete erasure. Separate review is needed for shared chat, mutual decisions, safety reports, blocks, audit history, old scoring and embedding generations, external providers, backups and retention periods. Do not reuse account IDs. Never use sandbox cleanup as assurance that external copies were removed.

The local smoke suite creates fictional pairs with four verified roles and current contact permissions. It exercises browser cancellation, missing server configuration, owner confirmation, participant and wali deletion, removal across page boundaries, stale authorization, repeated delivery and late creation and verification events. It uses loopback Auth and Firestore emulators and invokes the exported trigger with the deleted fixture after local Auth deletion. Deployed trigger delivery, real-provider cleanup and native account removal remain unverified.
