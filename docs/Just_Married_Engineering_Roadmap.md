# Just Married engineering roadmap

Revised 20 December 2026 · Sweden pilot · Working branch for PR #5

## Product decision

Just Married is one participant-facing service with one matching network. Adults can register directly. A student association, marriage group, independent matchmaker, imam, mosque, creator or personal contact may share a Just Married link. An invitation is optional and carries no authority. No partner owns accounts, approves access, sees who joined, runs a private pool or controls matches. No white labels, group rosters, institutional onboarding requirement or cross-community switch.

A participant who joins through a university and one who registers directly can be introduced on identical terms. Apply reciprocal preferences, distance or relocation choices, age and safety rules, verified identity and verified wali relationships before ranking. Explicit matching consent remains separate from registration and optional attribution. Preserve pauses, withdrawal, blocks and deletion. An introduction requires mutual acceptance followed by independent approval from both verified walis. No founder action in the normal journey.

A single network does not merge test and production records, override individual privacy choices or make profiles publicly searchable. Never use campaign membership, link tokens or referrer identity in matching, model input, tuning, discovery filters, pricing, contact decisions, verification or participant-facing explanations.

## Implementation sequence

The IDs below follow the original engineering plan. Older branch names and tuning commits use a different numbering scheme. “Present” describes code, not production acceptance.

| Stage | Present | Remaining acceptance work |
| --- | --- | --- |
| P0 · JM-01 · Reproducible baseline | Beam graph smoke, synthetic contracts, backend CI, adaptive refresh and versioned vector migration | Verify packaging, routing, retry and one controlled staging event end to end. Fix voice startup and include it in CI. |
| P0 · JM-02 · Contracts and shared network | One registry, stable question IDs, incremental matching and outbox. The adaptive sandbox requires versioned opt-in, one canonical verified wali relationship and session-bound adult identity evidence for both people. Profile age cannot qualify anyone. | Define how verified age stays current for age preferences. Align remaining legacy readers and enforce reciprocal geography, canonical confirmed-answer writes, content-free events and durable pair decisions across refreshes. Prove edits, retries, stale results and revocation through every client. |
| P0 · JM-03 · Safety and participant access | Web signup, referral counting, adult identity verification and matching consent are separate. Synthetic tests exercise the [identity contract](identity-verification.md), protected web route, signed events and revocation. Block/report, mutual decisions and supervised communication exist in part. | Verify provider permissions and delivery in isolation. Connect wali invitations, phone onboarding and native clients. Complete consent, withdrawal, deletion and log redaction. Remove deception penalties. Require both wali approvals before contact and continuous presence of both in video. Exercise rules, role boundaries, verification replay and delivery suppression. |
| P1 · JM-04 · Evaluation | Synthetic benchmark, holdouts, metrics, bounded parameter promotion and embedding migration | Grow independently reviewed multilingual cases, compare structured baseline and ablations. Measure hard violations, directional precision, recall, NDCG, question utility, redundancy, latency and cost. Synthetic tests never authorize production promotion. |
| P1 · JM-05 · Matching quality | Attribute and preference retrieval in both directions, compatibility reranking, versioned tuning | Capture polarity, hard versus flexible requirements, importance, uncertainty and corrected evidence. Calibrate compatibility separately from interview coverage. Evaluate relocation, extraction, cache, model and question choices before changing defaults. |
| P2 · JM-06 · Knowledge | Existing foundation questions | Build a versioned, sourced catalogue of 20–30 proposed marriage insights with relevance, sensitivity, follow-ups and review status. |
| P2 · JM-07 · Discovery | Research planned | Compare single-model and paired fictional spouse simulations offline for novelty, cultural usefulness, duplication, sensitivity and cost. Generated material stays experimental. |
| P2 · JM-08 · Interview and learning | Five interview layers exist | Add reviewed layer-six questions with skip, fatigue, deduplication and provenance controls. Test one original story in text, illustration and animation with progressive context and reflection. Never penalize changed perspective. |
| P3 · JM-09 · Outcomes | Operational events exist in part | Track introductions, meetings, progression, opt-in feedback and mutually confirmed marriage separately. Exercise test checkout and refund reconciliation. |
| P3 · JM-10 · Research | Experiment tooling exists | Require sufficient consented representative outcomes, participant and time splits, and baseline comparisons before specialized encoder training. Never train on fabricated relationship outcomes. |

## Pilot delivery and acquisition

1. **Direct registration and referrals.** Use the same branded signup and terms for every source. Optional, expiring campaign links count only consenting new signups. Keep aggregate counters and deduplication outside participant and matching data. The web account menu provides a separate matching opt-in and withdrawal flow. See [the referral contract](referrals.md).
2. **Integrated clients.** Complete web, voice, iOS and Android journeys in English, Swedish, Arabic with RTL, and French. Preserve native identifiers. Retain only confirmed editable answers from voice. Show compatibility estimates alongside separate interview coverage. A signup or prototype screen is not a working introduction.
3. **No-spend validation.** Exercise synthetic identities, local emulators, access tests, safety failures, lifecycle and refunds. Test €100 per managed search through Stripe sandbox only. At six calendar months from payment issue one full refund unless both participants confirm marriage to each other through that search by the deadline. Define free versus paid participation before activating checkout. No live charges or paid model evaluations.
4. **Before external participation.** Pass P0 across all clients, verify staging and operational safeguards, then obtain separate approval for real outreach. Start with opt-in posts and workshops via student associations and marriage organisers. Test Uppsala and Stockholm first. No scraped lists, unsolicited member messages or disclosure of participation. Partners receive no dashboard or personal data.
5. **Network quality.** Measure the share of verified, consenting active participants with at least one mutually eligible candidate across the network, interview completion and drop-off, time to first proposal, mutual acceptance, approvals and introductions. Track acquisition separately from these outcomes. Check the existing 200-record adaptive pilot limit before recruitment. Never split pools or silently truncate results to bypass it.

Gate A requires the P0 safety and reliability evidence before real participants. Gate B requires a repeatable evaluation report before expansion or specialist training. Hosted demos, deployment, budgeted experiments and real-participant validation remain separate decisions.
