# Just Married voice interview

An authenticated adult participant starts a private interview from the web assistant or the configured [native Talk tab](../native/docs/ANSWER_REVIEW.md). The participant chooses English, Swedish, Arabic or French. A referral has no effect on access. Matching consent remains a separate decision.

## Confirmation boundary

1. The client requests a session from `marriageFunctions-startVoiceInterview`. The callable checks verified contact and the current adult identity proof. It selects a fresh room, binds a five-minute join token to the participant and dispatches `just-married-interview`. The separate, participant-only session ID expires after an hour. Starting a new interview invalidates the previous session for verification status, history, draft review and writes.
2. The worker checks room and participant identity. For `verify_identity`, the client accepts an empty object from the room agent and sends its own private session ID to `marriageFunctions-checkInterviewIdentity`. The callable checks the current interview and identity together. The agent receives only `true` or `false`. An unavailable or stale result always returns `false`. The worker’s only answer tool proposes a single draft over LiveKit RPC. The worker has no Firestore client or save tool. Room transcription output and SDK session recording are disabled. A spoken “yes” has no write path.
3. The client accepts a proposal only from the room agent. Web and native clients pass the private session ID to `marriageFunctions-getReviewableAnswers` for each history request and proposal. The callable checks the owner, adult evidence, active interview and expiry. Only its bounded, confirmed profile can be returned to the agent. The participant can edit the text, then choose **Confirm and save** or **Discard**. Dismissal, disconnect and a two-minute review deadline clear unsubmitted drafts. A confirmation already submitted can complete after disconnect. A missing response is not proof that a write failed. Check the saved profile before trying again.
4. The callable `marriageFunctions-updateUserAnswers` requires a verified account and an explicit confirmation. It checks the current identity proof, voice session, question and expected revision in one transaction. Only the authenticated owner can edit an existing profile answer. Retries for the same confirmed revision return the original receipt. An intervening edit requires fresh review.
5. The transaction updates `QAS`, creates a metadata-only receipt and queues matching work. Both event modes carry identifiers and layer without question or answer text. Workers load confirmed content from the authoritative Q&A snapshot. Existing answers without confirmation metadata are excluded from the worker’s profile read until confirmed through an edit. The saved-answer count, voice history and matching input require a valid question ID, a supported layer, nonblank text, a confirmation timestamp, a revision and a profile or voice source. A valid section is also required for voice history. Owners can still review and edit older rows. The worker never imports historical transcripts.

## Reading a saved profile

The web profile calls `marriageFunctions-getUserQA` with an empty object. The server verifies contact, current adult evidence, role and document ownership in the same way as native answer review. It returns validated questions, answers, revisions and display metadata. No client can read the raw `QAS` document, notification settings document or internal next-question suggestions. Review alerts use their own settings handler.

The confirmation transaction also writes just the server time to `ANSWER_REVISIONS/{uid}`. The owner's browser listens to this document and requests a fresh projection after an edit, including edits from another device. A retry that reuses a receipt leaves the timestamp unchanged. The listener ignores cached or superseded results. Account deletion removes the timestamp. Release the callable, rules and clients together and retire any clients using direct reads.

## Runtime configuration

- Bind the functions secrets `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` and `LIVEKIT_WEBSOCKET_URL` (a secure WebSocket URL). Keep supervised video authorization separate.
- Give the worker `LIVEKIT_URL`, `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` for the same LiveKit project. Use application default credentials restricted to model access. Set `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` and `JM_VOICE_MODEL` to the approved Vertex Live configuration. Do not supply Firebase Admin credentials or transcript storage access.
- Build from `livekit-openai-agent/`. The worker listens on port 8081 for health checks. Deploy the named worker and callable contracts together with the web client. Drain older workers with direct database access before accepting calls.

## Verification

From the repository root, in an isolated Python 3.11 environment, run the following commands.

```sh
python -m pip install -r livekit-openai-agent/requirements.txt
python -m unittest discover -s livekit-openai-agent -v
python livekit-openai-agent/main.py start --help
```

The web integration workflow builds the container and checks the browser flow against local Auth and Firestore emulators. It uses a synthetic proposal generated by the Python tool, verifies the signed dispatch token and checks writes before and after review. It does not open a microphone or call a paid model.

Before a live pilot, verify the named deployment, microphone permissions, speech quality, review timing, edits, disconnection and provider retention settings in an isolated environment with approved budget. A healthy worker alone does not establish those properties.
