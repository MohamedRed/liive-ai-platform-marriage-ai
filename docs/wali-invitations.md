# Wali invitations in the sandbox

A participant chooses a wali they already know. Just Married sends no invitation, stores no contact address for this purpose and never discloses registration to a community. Each person signs in to a separate account. The server accepts this flow only with `JM_IDENTITY_ENVIRONMENT=sandbox`.

## Private exchange

Every invitation, claim, attestation and final confirmation requires a session with verified email or a verified phone sign-in. If the caller loses verification, the server leaves pending codes unchanged. Both people can still view their own assignments, cancel an invitation or revoke a link.

1. A participant with current adult identity evidence opens **Wali relationship**, chooses the relationship and creates an invitation. Share the code privately with the intended wali. It expires after 24 hours. Only one invitation can be pending per participant.
2. The recipient verifies their email or phone, signs in and chooses **I have a wali invitation** before starting participant identity verification. They enter the code and independently choose the relationship. Choosing **Use this account as a wali** dedicates that account to the wali role. It is ineligible for matching, even after a relationship ends. An existing wali can also claim an invitation. A participant with an identity session, preferences, active matching, answers or an active relationship cannot switch roles this way.
3. The wali completes their own adult identity check, returns to **Wali relationship**, reviews the relationship and explicitly confirms. They give the new return code to the inviting participant privately. Regenerating a return code invalidates the previous one.
4. The participant refreshes their view, checks the relationship and enters the return code to confirm. Only this final transaction creates the canonical relationship. Neither person joins matching or approves an introduction through these steps.
5. Either person can cancel a pending invitation or end a relationship. The server immediately changes the relationship version and queues a matching refresh. A new relationship requires a new exchange. An expired or revoked identity prevents activation and access to introductions.

Verified walis can review mutual proposals under **Introductions** on the onboarding page. Each wali makes a separate decision. See [introduction permissions](introductions.md).

## Native exchange

In a configured Android or iOS build, sign in on the Wali tab. A new wali must claim the invitation **before** starting identity verification in Profile. After claiming, complete identity verification in Profile and sign back in on the Wali tab. An existing wali can also claim an invitation. The server decides which account can claim. A current adult proof is required to attest. The other person must confirm with the return code.

The apps hide issued codes after two minutes or when leaving the screen. This does not change the server’s 24-hour invitation lifetime. Refresh before using a new return code. A removal requires a second action. The server checks current assignments and their revisions even if a client displays an older view. Wali proposal review is separate from confirmation of the relationship.

## Evidence and limits

The sandbox records mutual attestation between two accounts with independently verified adult identities. This establishes agreement and control of the exchanged codes. It does not establish legal authority, family ties or religious eligibility. Validate the relationship evidence policy before considering any use with real people.

The authenticated `marriageFunctions-manageWali` callable supports `list`, `invite`, `claim`, `attest`, `confirm` and `remove`. It derives the caller and both assignments on the server. The list reports the caller’s own role, current verification and eligibility to claim. Each row contains only a revision reference, stage and relationship. Credential material does not appear in URLs, account projections or logs. The server stores only code digests. It rejects stale actions, replaced evidence, wrong recipients, reused codes and conflicting active links. A lost invitation code requires cancellation and a fresh exchange.

Client reads and writes to invitations, wali accounts and relationships are denied by Firestore rules. Pending records are removed on cancellation or successful confirmation. Expiry prevents further use. A new invitation replaces an expired one. Storage cleanup and retention for abandoned, expired and revoked records remain open.

The web smoke suite uses isolated Auth and Firestore emulators. Two browser sessions exercise the private exchange, separate verification, wali review screen and revocation. Matching, decisions, chat and video admission use relationships created through the same callable. Native tests cover request fields, role boundaries, invalid codes and stale references. Both devices still need an end-to-end check in an approved sandbox.
