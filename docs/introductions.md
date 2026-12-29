# Introductions in the isolated sandbox

The ranking worker proposes a pair. Only the decision service can record acceptance, wali review or withdrawal. Direct clients cannot read or write ranking documents, decisions, exclusions, notification records or supervised messages. Configure the matching workers and the Node service with the same sandbox identity environment. Never copy a legacy acceptance into the new ledger. Regenerate proposals using the current worker.

## Evidence and consent

Each ranked row contains a stamp for each person. Python and Node use the same compact UTF-8 JSON and Firestore microsecond timestamps. The stamp binds the participant ID, Q&A, profile, identity verification, canonical relationship, wali identity, age window and wali account. Both people and their two walis must be distinct. The pair revision combines both stamps in sorted order. This revision identifies the evidence, never authorizes a call by itself.

A refresh can reorder or drop a row without losing a current acceptance. A dropped row has no current score. Changing the evidence requires a fresh proposal and new decisions. A block, withdrawal, expiry or revocation prevents use of a previously accepted introduction. Declining, unmatching or a wali declining permanently excludes the pair in either direction. An exclusion is checked independently of the stamp so it does not affect unrelated introductions.

## Signed-in calls

Use the Firebase callable prefix `marriageFunctions-`. The service derives the caller from authentication.

- `getMatchOverview` returns current proposals and the caller’s current accepted pairs. The optional numerical compatibility estimate is on a 0–100 scale. `getMatchSummary` counts confirmed answers separately. Neither call discloses interview content or another person’s one-sided decision.
- `acceptMatch`, `declineMatch` and `unmatch` require `matchedUserId` and `revision`. Acceptance checks the caller’s proposal. Unmatch can revoke a recorded acceptance during a pause. The caller can opt out of their wali’s notification with `notifyWali: false`. Both approvals are always required.
- `getWaliReviews` returns only the caller’s verified assignments after mutual acceptance. `reviewIntroduction` requires the assigned `userId`, `matchedUserId`, `revision` and boolean `approve`.
- `sendSupervisedChatMessage` checks both acceptances and both approvals in the write transaction. A retry with the same `idempotencyKey` returns the original receipt. `getSupervisedChatMessages` checks the same evidence. A wali passes the assigned participant as `userId` and has read access only. Messages are scoped to one pair revision.

The delivery worker claims a pending notification by document version and checks the current assignment and decision before sending a generic account update. An expired lease permits recovery. External delivery cannot be made atomic with Firestore and a crash after sending may cause a duplicate. No live delivery was exercised.

The local registration smoke suite uses synthetic accounts, the Auth and Firestore emulators, a Python ranking fixture and the real Node handlers. It tests concurrent retries, independent approvals, refreshes, stale actions, permission checks, withdrawal, blocking and suppression. It does not establish continuous supervision of live video or production readiness.
