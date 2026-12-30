# Pilot measurement and research checks

## Network snapshot

The [offline summary](../dataflow/pipelines/streaming/evaluation/pilot.py) takes one complete fictional snapshot, one journey per active participant, and one current proposal per unordered pair. Use a single observation window and current revisions. Acquisition counts remain separate. The result contains counts, rates and elapsed time only.

Count active, identity-verified participants with current matching opt-in, including people awaiting preferences or a wali. Paused, hidden, suspended, deleted or withdrawn profiles leave the cohort. Coverage is the fraction of this cohort with at least one candidate who passes the matching policy both ways, before ranking. A person with several eligible candidates contributes once.

Count completion and explicit stops per started interview. Leave unfinished sessions open until an approved inactivity rule exists. Measure median elapsed time from enrollment to the first proposal among recipients and report the number still waiting separately. Count mutually accepted proposals, individual wali approvals, fully approved pairs and introductions separately. A zero denominator produces an unavailable rate.

The [adaptive registry](../dataflow/pipelines/streaming/transforms/live_vector_registry.py) checks up to 201 records. More than 200 records stops candidate selection. Even inactive generation pointers count. Measure the actual registry before recruitment and plan headroom. Reassess capacity, cleanup and transaction costs before increasing the limit. Never truncate a snapshot or partition the network. The summary also rejects an oversized active cohort. The tests verify the boundary in memory. They do not measure a deployed registry or a real pilot.

## Research evidence

The [offline audit](../dataflow/pipelines/streaming/evaluation/research.py) has no participant reader, export, training path or production approval. It requires a protocol with a research-specific consent version, development cutoff, observation end, minimum pairs per split, minimum observed support for each class, reference shares and permitted deviation. There are no default sample sizes. A reviewed sampling and power analysis must establish them, including the effects of selection and missing reports.

The proposed audit compares mutually reported marriage with mutually reported ending of a search together. Review that endpoint, observation horizon and censoring before any study. Silence, withdrawal, privacy settings, a refund, a meeting and one-sided reports cannot supply a negative label. Each participant must have a separate, distinct grant receipt tied to their own identifier and the exact protocol version. The current grant must start by prediction time and remain uninterrupted until the audit. An expired or withdrawn grant, a changed receipt after renewed opt-in or a receipt shared between participants invalidates the audit. The caller supplies the actual audit time separately from the end of the observation window. Expiry is exclusive. Check withdrawals again before any later use. Remove withdrawn observations and repeat the full audit. Never train on fictional, simulated or synthetic relationship outcomes.

Each participant can occur only once in this conservative design. Predictions must precede observations. Development observations end before the cutoff. Holdout predictions begin at or after it. Reject observations crossing that boundary. Both splits must meet the reviewed reference shares and support requirements. Compare frozen simple and incumbent probability baselines on identical pairs using mean squared probability error (Brier score, lower is better). Keep interview coverage separate.

### Offline provenance check

The [signature check](../dataflow/pipelines/streaming/evaluation/provenance.py) exercises independent review, forecast and grant-registry signatures and a distinct verification key for each subject. Call `verified_audit` with the trusted public keys separately from the evidence. It verifies a protocol approved before prediction. Each frozen forecast binds the protocol, two subjects, grant receipts, stratum, timestamp and both predictions. Each subject signs their own report and time for that exact forecast. Both times must follow prediction. The later report establishes when the pair's observation becomes available.

The verifier generates a new challenge for each audit. The grant registry must sign this challenge, the audit time and the exact set of current grants. Replaying a previous response fails even within the same clock interval. A valid signature for a revoked grant still fails the underlying consent check. The result contains aggregate metrics and an explicit prohibition on training.

Run `python3 -m unittest dataflow.pipelines.streaming.tests.test_provenance` in the matching environment. The test uses the installed `cryptography` library and temporary Ed25519 keys in memory. It never writes keys or a study dataset.

These signatures can establish which supplied key authenticated a statement. Key ownership, reliable timestamps, complete sampling, the truth of a report and lawful use all need independent verification. The local protocol has no trust registry or real signers. A caller-provided label or consent string cannot prove provenance. Verify source authenticity, separate consent records, lawful retention, representative sampling, outcome validity, frozen predictions and independent review before considering specialist training. There is no approved study or outcome dataset. Test values exercise rejection paths and arithmetic only.

Run `python3 -m unittest dataflow.pipelines.streaming.tests.test_pilot dataflow.pipelines.streaming.tests.test_research` in the matching environment.
