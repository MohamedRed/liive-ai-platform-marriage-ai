# Sandbox outcomes and managed search

These [server-side functions](../functions-nodejs/src/domains/outcomes) are for fictional records in the local Firestore emulator only. No callable, checkout button, webhook or scheduled job is registered. Matching, eligibility, referrals and contact decisions never consult the ledger. All four sandbox collections use the default client deny rule.

## Independent events

The exercise identifies an introduction by the ordered pair, current approval revision and optional search ID. Before each report the transaction checks the two participants, their verified identity, current consent, exclusions, current revision, mutual acceptance and independent approvals from two distinct verified walis. The server fixture supplies the acting participant, approved introduction and trusted clock. A payment does not authorize a meeting.

The introduction, reported meeting and reported progression are separate milestones. Each report has its own participant slot. Both participants must report the same milestone to produce a joint timestamp. Reporting progression requires that participant’s meeting report. Neither milestone implies a marriage. Marriage requires explicit independent declarations from both participants for that exact introduction. There is no inference from message activity, a video session, feedback, elapsed time or inactivity.

Optional helpfulness feedback requires its own affirmative consent and accepts one boolean. Withdrawing it removes the response, consent and participant fields even after contact ends. A replay marker prevents restoring the response. The fixture collects no narrative, audio or interview content and grants no research consent. Delete the entire ephemeral emulator after the check. The design needs retention, correction, dispute and deletion review before any use outside synthetic exercises.

## Refund decision

A fictional checkout is bound to an opaque search ID and owner. The Stripe SDK encodes one €100 payment in EUR. Its in-memory transport makes no network calls. The test settlement requires the bound test checkout, paid status, the matching successful test payment event, search metadata, currency and full amount. A payment intent can settle only once.

The exercise takes the successful payment event time as the start. It adds six calendar months in UTC, preserving the time of day and clamping to the last day of a shorter target month. Confirmations exactly at that instant count. For example, 31 August 2023 at 14:15:16 UTC ends on 29 February 2024 at 14:15:16 UTC. Confirm the contractual timezone and payment timestamp before activating a service.

Only a mutual marriage confirmation for the same couple, revision and search by the deadline cancels the refund. Repeated reports by one person, reports from different searches or a late second report still require a full refund. The exercise checks immediately after the inclusive cutoff. The transaction first reserves the obligation, then reconciles provider receipts before issuing a full refund with a stable key. Pending receipts remain open. A retry after a lost reply can recognize the completed refund. Multiple or conflicting receipts, a failed refund, or a missing receipt beyond the automatic retry window require review. Never mark these as paid back. The local retry window is 23 hours from reservation.

## Verification and limits

The backend tests exercise calendar arithmetic and the installed Stripe SDK against an in-memory responder. The web integration workflow runs [transaction and replay tests](../scripts/registration-smoke/outcomes.cjs) with synthetic members, walis, test payment events and simulated refund receipts. They include a lost acknowledgement, concurrent calls, cross-search reports, a late confirmation and revocation.

Provider-signed events, actual Stripe test checkout, clearing and dispute handling, delayed delivery, clock synchronization, authorized server attribution of each introduction to a search and verification on all clients remain open. Decide free versus paid participation before activation. Obtain authorization before any provider run. No live charges or participant data.
