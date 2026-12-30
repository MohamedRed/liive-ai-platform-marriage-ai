# Marriage AI Dataflow Module

This module contains Apache Beam data processing pipelines for the Marriage AI platform, enabling real-time user matching and profile processing at scale.

## Overview

The Dataflow module implements data processing pipelines that:

1. **Process user profile data** in real-time and batch modes
2. **Generate embeddings** of user profiles using OpenAI
3. **Match users** based on compatibility scoring and vector similarity
4. **Calculate trust scores** for user responses
5. **Update matches in Firestore** when user profiles change

These pipelines are designed to run on Google Cloud Dataflow, Google's fully managed service for executing Apache Beam pipelines.

## Directory Structure

```
dataflow/
├── pipelines/                   # Pipeline implementations
│   ├── batch/                   # Batch processing pipeline
│   │   ├── batch.py             # Main batch pipeline code
│   │   ├── Dockerfile           # Container definition for batch pipeline
│   │   ├── requirements.txt     # Python dependencies
│   │   └── template_spec.json   # Flex template specification
│   └── streaming/               # Streaming processing pipeline
│       ├── streaming.py         # Main streaming pipeline code
│       ├── Dockerfile           # Container definition for streaming pipeline
│       ├── requirements.txt     # Python dependencies
│       └── template_spec.json   # Flex template specification
├── scripts/                     # Utility scripts
│   ├── deploy_flex_templates.sh # Script to build and deploy pipeline templates
│   ├── create_test_profiles.py  # Script to generate test user profiles
│   └── simulate_streaming_updates.py # Script to simulate streaming events
└── setup.py                     # Package setup file
```

## Pipeline Types

### Streaming Pipeline (`pipelines/streaming/streaming.py`)

The streaming pipeline processes user profile updates in real-time:

1. Listens for user profile update events from Pub/Sub
2. Fetches complete user profiles from Firestore
3. Generates embeddings for user profiles using OpenAI
4. Stores embeddings in Pinecone vector database
5. Queries for potential matches based on vector similarity
6. Reranks matches based on compatibility scoring
7. Rechecks hard constraints and current source versions
8. Updates matches in Firestore
9. Optionally triggers notifications or voice agent interactions

### Batch Pipeline (`pipelines/batch/batch.py`)

The batch pipeline processes user profiles in bulk:

1. Processes all user profiles periodically
2. Updates embeddings for all users
3. Regenerates matches for all users
4. Updates the match database in bulk
5. Can be scheduled to run daily/weekly

## Prerequisites

Before using this module, you'll need:

- Google Cloud Platform account with Dataflow API enabled
- Apache Beam SDK for Python
- Access to OpenAI API for embeddings
- Pinecone account for vector database
- Firestore database for user profiles and matches
- Pub/Sub topics configured for streaming updates

## Dependencies

The streaming launcher and Beam workers use Python 3.11 and the same [requirements file](pipelines/streaming/requirements.txt). Linux x86-64 builds use the pinned CPU wheel for PyTorch.

## Setup and Deployment

### 1. Configuration

Streaming deployment configuration is externalized. Copy the committed example,
fill real values, and keep the local file uncommitted:

```bash
cd dataflow/pipelines/streaming
cp deploy_flex_templates.env.example deploy_flex_templates.env
$EDITOR deploy_flex_templates.env
```

Alternatively, export the same variables in the shell or point `DEPLOY_CONFIG` at
a different env file:

```bash
DEPLOY_CONFIG=/secure/path/streaming-staging.env ./deploy_flex_templates.sh --check-only
```

The deploy script rejects missing settings. Keep credentials and project-specific files outside the build context.

### 2. Check streaming delivery before a release

Use the [local delivery check](#confirmed-answer-delivery) first. In a separately approved staging environment, run the following from the streaming directory with trusted configuration.

```bash
./deploy_flex_templates.sh --check-only
```

This command reads cloud metadata. It exits before enabling services, creating resources, uploading files, building images or starting jobs. An explicitly selected missing config file stops the command. The script sources the config as shell code.

Set `FUNCTIONS_REGION` to the actual region of the deployed Gen 2 answer publisher and scheduled retry function. The [route check](pipelines/streaming/scripts/check_routes.py) reads each function's state, runtime identity, topic and adaptive mode using [gcloud functions describe](https://docs.cloud.google.com/sdk/gcloud/reference/functions/describe). Both functions must be active in the selected project and agree with the consumer. An omitted or empty adaptive flag follows the existing Functions default of true. The operator needs [Policy Troubleshooter](https://docs.cloud.google.com/sdk/gcloud/reference/policy-intelligence/troubleshoot-policy/iam) access. Only an explicit grant of `pubsub.topics.publish` to each runtime identity on the immediate topic passes. Unknown permission or an unavailable check blocks launch.

The [preflight](pipelines/streaming/scripts/preflight_deploy.py) checks required commands, placeholders, Secret Manager metadata (`OPENAI_API_KEY`, `PINECONE_API_KEY`), the immediate topic, the Dataflow worker service account and the reranker instructions PDF in GCS. It does not read or print secret values. For the worker, the current IAM permissions check recognizes direct unconditional project bindings for these roles.

- `roles/dataflow.worker`
- `roles/datastore.user`
- `roles/pubsub.subscriber`
- `roles/secretmanager.secretAccessor`
- `roles/storage.objectAdmin`
- `roles/artifactregistry.reader`

Narrower resource-level grants need separate verification. The standalone preflight supports `--skip-iam-checks` for diagnosis. The release script always checks IAM. Do not broaden grants simply to pass this check.

**Legacy mode only.** With `ADAPTIVE_REFRESH_LIVE=false`, configure a distinct delayed topic, three queues, task location, a positive delay and two HTTPS callback URLs without embedded credentials, query strings or fragments. The worker also needs `roles/pubsub.publisher` and `roles/cloudtasks.enqueuer`. The Cloud Tasks service agent needs `roles/iam.serviceAccountTokenCreator` on the worker for delayed publications (`OAuthToken`) and callback requests (`OidcToken`). Adaptive delivery omits these parameters and checks.

### 3. Deploy the streaming Flex Template

Running `./deploy_flex_templates.sh` without the flag creates or updates resources, builds a container and starts a billable job. Use it only with release approval. A successful preflight cannot establish managed delivery, provider behavior or exclusive ownership of the queue.

1. After the checks, the script stages only the active Python package, entry point, dependency files and build checks in a new temporary directory. It submits this context to Cloud Build. A missing image digest stops the release. The [Flex Template](https://docs.cloud.google.com/dataflow/docs/guides/templates/configuring-flex-templates) references the verified digest in Artifact Registry. The script checks the publisher routes and permissions again before starting a job.
2. The launcher runs `launch.py`. Beam stages the worker source distribution through `setup.py` and installs the requirements separately. The [launcher owns the runner, project, region, job name and template location](https://docs.cloud.google.com/dataflow/docs/guides/templates/run-flex-templates). Keep those fields out of the template parameters.

### 4. Run the Pipelines

#### Streaming Pipeline

Use the streaming deployment command in section 3. It also starts the job. Confirm that no legacy or second adaptive consumer is writing to the same project before launch.

#### Batch Pipeline

To launch the batch pipeline:

```bash
gcloud dataflow flex-template run "user-matching-batch-$(date +%Y%m%d-%H%M%S)" \
    --project="your-project-id" \
    --region="your-region" \
    --template-file-gcs-location="gs://your-bucket/templates/batch-pipeline.json" \
    --parameters="pinecone_region=us-west1-gcp,pinecone_index=user-embeddings,top_k=50"
```

## Testing the Pipelines

### Confirmed answer delivery

Use Python 3.11, Node with the Functions dependencies installed and Java 21. From the repository root, run the following in an isolated Python environment.

```bash
python3 -m pip install wheel setuptools -r dataflow/pipelines/streaming/requirements.txt
npm --prefix functions-nodejs install --legacy-peer-deps --ignore-scripts --no-audit --no-fund
npm --prefix functions-nodejs run build
functions-nodejs/node_modules/.bin/firebase emulators:exec --only firestore,pubsub \
  --config firebase.matching.json --project demo-jm-routing \
  'bash scripts/matching-smoke/run.sh'
```

This check stages the launcher, builds and installs a worker source distribution outside the checkout and verifies the imported worker path. A synthetic verified adult confirms one answer while the topic is absent. The outbox retains the request. The check adds obsolete interview fields to the pending record and retries while the topic is still absent. It verifies removal of those fields from failed, malformed, exhausted and successful records. It also checks stale retry snapshots and delayed receipts after deletion. After creating the emulator topic and subscription, the scheduled handler delivers the retry and recovery messages. The test feeds those bytes into a Beam TestStream, injects a transient worker failure and advances processing time. It checks that one retry commits the current version, duplicate deliveries leave it unchanged and a mismatched message produces a content-free error.

The account has no matching opt-in. The expected result is an empty match set with no model or vector service calls. This test does not exercise cloud IAM, Dataflow-managed subscriptions or paid ranking.

For a separately approved staging run, record the image digest and job ID, check both deployed publishers, then trace one synthetic confirmation by event ID from the outbox to the refresh queue and committed evidence generation. Verify that recovery keeps the original request ID and replay leaves the completed generation unchanged. Collect identifiers and counts only. Keep the environment isolated from real accounts and stop the staging job after verification.

### Runtime import smoke

Before building or deploying the streaming Flex Template, install the streaming
requirements in the same Python environment that will build the template and run:

```bash
python3 dataflow/pipelines/streaming/scripts/runtime_smoke.py
```

This checks import-time dependencies such as `apache_beam`, Google Cloud SDK
clients, Pinecone, OpenAI, `sentence_transformers`, and `PyPDF2` without
initializing cloud clients or downloading model weights. The streaming pipeline
Dockerfile runs `python runtime_smoke.py` during image build, and the
backend production readiness GitHub Action runs the repository-level smoke after
installing `dataflow/pipelines/streaming/requirements.txt`, so missing runtime
packages fail before deployment.

### Streaming graph and refresh window contract

In both modes a confirmed answer event contains routing information only. The outbox publisher rebuilds records from an allowlist before retrying and on every delivery outcome. It preserves the document ID, validated routing fields, original creation time and attempt count. An invalid route goes to a dead letter without its payload. Exhausted retries keep only the validated route and delivery metadata. The scheduled scan skips changed, deleted and acknowledged snapshots. A message already handed to Pub/Sub cannot be recalled. No historical records are scanned outside the pending queue. A legacy consumer reads the current question and answer from the same verified Firestore snapshot as the participant. Old event bodies cannot supply an answer. Both ranking passes use current Q&A and reject superseded evidence. Dead-letter records contain the processing stage and UTC time only. Use the protected durable work queue for recovery.

The legacy graph (`--adaptive_refresh_live=false`) uses fixed event-time windows of 15 seconds by default
(`--matching_window_seconds`, or `MATCHING_WINDOW_SECONDS` in deployment config).
All branches inherit these windows. Verified users' history reads and
scoreboard-triggered reranks are coalesced by user within each window. This is
not an exactly-once guarantee for individual answer edits: concurrent edits
and stale writes across windows still require version guards.

The pilot setting emits no late panes (`allowed_lateness=0`). Events delivered
after the watermark has closed their window can miss grouped refresh work;
late-event reconciliation/replay must be validated before a real deployment.
A completed refresh is also not a guarantee that every upstream cloud write
succeeded. Verify no-hit/empty-answer and partial-failure behavior separately.

Run credential-free import, graph construction, and grouped data-contract tests
in an environment with streaming dependencies installed:

```bash
python3 -m unittest dataflow.pipelines.streaming.tests.test_streaming_runtime_contracts -v
```

The full graph test builds and serializes the unbounded Pub/Sub graph without
launching a runner or setting up live service clients. The bounded DirectRunner
tests exercise grouping with fictional inputs. Neither constitutes an
end-to-end cloud execution test.

### Adaptive refresh learning (shadow mode)

For shadow-only analysis of the legacy graph, set `ADAPTIVE_REFRESH_LIVE=false`
and `ADAPTIVE_REFRESH_SHADOW=true` in staging configuration (or pass both
corresponding command-line flags). Shadow-only mode is off by default and
cannot be combined with live adaptive mode, which already learns automatically.
This does not modify the legacy `MATCHING_WINDOW_SECONDS` setting.

The shadow branch observes verified answer-event timestamps, replays six
aligned fixed-window intervals (2, 5, 10, 15, 30 and 60 seconds), and uses
bounded bit masks to estimate occupied refresh windows, average queue delay,
and worst queue delay per user/minute. User keys are removed before aggregation.
Every 15 minutes with data, a shared stateful learner combines up to 24 hours
of unique aggregate reports and emits a recommendation in
`matching_interval_shadow` structured logs and Beam metrics. No answer content,
user IDs, demographic traits, or model prompts appear in these reports.
This analysis adds aggregation/shuffle work, but no additional model calls.

Defaults: retain the 15-second reference until 100 observed events; minimize
estimated wait + 15 seconds-equivalent per occupied refresh window; exclude
arms whose observed maximum queue wait exceeds 30 seconds; require at least
5% estimated improvement before recommending another interval. These are
initial proxy assumptions, not measured API costs, guaranteed end-to-end
latency, or a validated pilot objective. The 60-second arm remains visible as
a comparison. The learner does not automatically redeploy or change windows.

The `matching_refresh` metrics separately track ingress, history refreshes,
rerank requests, question refresh attempts, successful changed match writes,
and timestamp age in milliseconds at those stages. After grouping the
timestamp is window-derived; it is not an individual answer-to-display timer.
Actual inference cost, completion latency, error rates, late events, and user
engagement must be measured in staging before a guarded live experiment.

Final match and next-question document writes now compare the refresh-window
closing token inside a Firestore transaction. Older or repeated windows are
rejected; unchanged match fingerprints advance the token without issuing
duplicate downstream actions. This protects final document ordering, not the
upstream Pinecone delete/upsert and scoreboard edit races or exactly-once
delivery of Cloud Tasks. Late-event reconciliation and failure replay remain
deployment blockers. Do not run live adaptive timers until those are addressed.

### Automatic adaptive refresh (isolated pilot mode)

The default `ADAPTIVE_REFRESH_LIVE=true` mode applies recommendations to
actual per-user processing-time timers, without redeploying for each new
interval. The deployed marriage Cloud Functions producer/recovery handler
uses the same true-by-default setting. For a legacy-mode override, explicitly
set `ADAPTIVE_REFRESH_LIVE=false` on both the consumer and producer. Stop the
legacy matching consumer before deploying the adaptive consumer in the same
project; never run both against the same MATCHES and NEXT_QUESTION_SUGGESTIONS
documents. A default change is not a deployment or a migration.

**Recovery.** Answer transactions persist a content-free pending-work marker.
Pub/Sub messages are wakeups; both delayed answers and explicit recovery wakes
read the latest Firestore Q&A/profile/verification documents. No late-event
watermark cutoff is used for this work. The existing five-minute recovery
function reserves due queue records and republishes them. A failed attempt
retains pending work and uses bounded retry backoff. A five-minute lease and
unique attempt token fence concurrent attempts; current long-running work
renews its lease transactionally while processing. Completed records are
periodically reconciled (15-minute due time) to discover changes in candidate
catalog or source versions, including candidate arrivals and edited profiles.
A recovery sweep can take longer than five minutes under load.

**Evidence.** The worker rebuilds changed source snapshots, reuses unchanged
vector generations, uses unique generation-specific Pinecone IDs in the
`adaptive-marriage-v1` namespace, verifies upsert visibility via fetch, and
only activates a complete generation after a transactional version check.
Retrieval filters on current eligible candidate generations and checks hit IDs.
Candidate evidence is staged under attempt-specific Firestore documents in
`MATCHING_REFRESH_EVIDENCE`. The final transaction validates the request,
source documents, catalog revision and all scored candidate versions, then
publishes the evidence pointer, MATCHES, optional next-question suggestion
and queue completion together. Vector IDs are registered durably before
upsert. The cleanup ledger fences retired/abandoned generations and retries
ID-specific deletes after a grace period during subsequent refresh activity.
It never authorizes deleting an active generation. Inactive generations
cannot affect retrieval even before physical deletion. Cleanup when there
is no refresh activity and historical retention still require operational
lifecycle work. In the isolated sandbox [owner deletion](../docs/account-removal.md)
removes the owner’s active manifest and staged evidence tree. Staging verifies
the lease and source in the same transaction as the writes. External vector
erasure remains unverified.

**Incremental answer processing (JM-02).** Compatible active vector manifests
now contain a server-only per-answer fingerprint and the associated vector IDs.
The fingerprint covers user, question ID, exact question/answer text, parsing
recipe and both model identifiers. Unchanged answers (including valid empty
parses) reuse existing embeddings; edited questions and answers are recomputed;
deleted answers are omitted. Missing cache entries fall back to fresh parsing.
Changing the recipe forces a rebuild during reconciliation; incompatible old
candidate manifests are temporarily excluded until refreshed. Bump the recipe
revision when editing parser instructions or embedding input formatting.

The worker still upserts a complete new generation with unique IDs and current
eligibility metadata. This preserves the existing atomic activation and cleanup
fences; no vectors are shared between generations. The optimization reduces
model calls, not necessarily vector-store writes. The server-only manifest
stores no raw Q&A or duplicate embeddings, but fingerprints are not anonymous
data and follow the profile retention/deletion policy. Added counters:
answer_cache_hits, answer_cache_misses, statement_embedding_calls,
answer_cache_fetch_errors. Maximum 2,048 nonempty answer records per refresh.

**Incremental evidence retrieval.** Successful published evidence also
records a short-lived query cache. A statement can reuse prior results only
when its float32 embedding, question and statement position, search filters,
scoring parameters and the entire eligible candidate generation set agree.
A new/removed/edited candidate or changed search configuration invalidates
the corresponding context. Cached hits are checked against current candidate
vector IDs and remapped to the new source vector ID. Empty successful
searches are explicit cache entries; missing evidence is not an empty hit.
The original query timestamp is preserved and expires after five minutes.
This is bounded reuse of approximate retrieval, not a guarantee that an ANN
search would return identical results at all times. Existing publication
fences still apply; cache read errors trigger fresh queries. Bump
QUERY_PIPELINE_REVISION when modifying search/weighting semantics.
Counters: query_cache_hits, query_cache_misses, query_cache_read_errors.
Ranking still runs on current profiles after retrieval.

**Automatic policy.** A shared learner uses verified answer arrival timings
(not recovery messages) and automatically writes the latest report to
`MATCHING_REFRESH_CONTROL/interval`. New batches read that policy: 2, 5, 10,
15 or 30 seconds; minimum 100 samples; at least 5% proxy improvement over
baseline for a non-baseline interval; report expiry 30 minutes. Invalid,
stale or unavailable recommendations revert to 15 seconds. A pending
deadline is never extended by later arrivals or policy changes. The proxy
compares aligned windows; it is not a measured inference-cost or
end-to-end latency optimum. Retrying failures is independent of scheduling.

**Pilot limits and behavior.** Maximum 200 active manifests, 512 statements
per source, 1000 evidence hits per candidate and 10000 hits per attempt.
The worker fails closed when limits are exceeded. Use a dedicated test index
and Firestore project with fictional profiles first. This path uses exact
Q&A snapshots for cross-encoding and LLM ranking, not stale profile summaries
or inferred truthfulness scores. It uses the existing adaptive question
layers, with optional question-stage errors preserving a suggestion when
selection cannot safely proceed. The reranking model is configurable
(default gpt-6-luna; provider availability must be tested). It deliberately
does not release notification or voice-call Cloud Tasks; a transactional
notification outbox and consumer idempotency are required before enabling
those production side effects. Changes that occur after a successful commit
are reconciled on subsequent refreshes, not instantaneously invalidated
in already-visible client results.

Do not enable against production before staging validates provider APIs,
Pinecone query visibility and cleanup, transaction conflicts, processing-time
timers across job replacement, recovery sweeps, and model costs. The branch
does not deploy or migrate existing users. Re-enroll existing pilot profiles
with normal answer/recovery wakeups before comparing coverage.


### Automatic matching parameter optimisation (JM-03)

In addition to the automatic interval controller, the adaptive consumer now
reads `MATCHING_REFRESH_CONTROL/matching_parameters` and pins one validated
policy to each attempt. The eight currently learned ranking parameters are
AP/PA preference weight, AA attribute similarity weight, statement retrieval
depth, reranking shortlist size, approved LLM model ID, reasoning effort,
non-reasoning temperature and completion-token budget. The initial values are the deployment
CLI settings. A missing, revoked, incompatible or expired policy falls back
to those settings. A policy update does not require a new Dataflow job.
Final publication transactionally checks the policy key; reconciliation
notices policy changes even if the profile and candidate catalog are unchanged.
The retrieval context includes search depth and evidence weights, so a changed
query recipe cannot reuse an incompatible query cache.

The scheduled evaluator runs bounded coordinate search around the current
effective policy. It compares exact production model methods on an isolated
exact cosine vector backend, rejects any hard exclusion violation, requires
no deterioration on aggregate and individual cases, and requires a
meaningful quality or workload improvement on both development and a
separate holdout. Only the selected neighbor and incumbent see the holdout.
The incumbent is retained when no candidate wins. Every successful learned
configuration has a monotonic revision; fresh validation of the same policy
can extend its seven-day validity without changing its revision. Revocation,
expiry, or a changed embedding/ranking recipe falls back automatically.
The worker compares the actual ranking instructions hash; a verified
mismatch revokes that revision. This is bounded local search, not proof of
a global optimum, calibrated marriage probability, or online A/B efficacy.

**One-time isolated staging setup:** install the scheduled workflow
`.github/workflows/automatic-matching-tuning.yml` on the repository default
branch and configure a dedicated Google workload identity/service account.
Restrict it to the staging benchmark input, the ranking PDF, the existing
model secret and the required Firestore policy/audit writes; restrict
workflow identity federation to trusted branches/workflows. Configure
repository variables `MATCHING_TUNER_PROJECT`,
`MATCHING_TUNER_WIF_PROVIDER`, `MATCHING_TUNER_SERVICE_ACCOUNT`,
`MATCHING_TUNER_DATASET_URI` (a restricted gs:// object),
`MATCHING_TUNER_PDF_BUCKET`, and `MATCHING_TUNER_MAX_MODEL_CALLS` (positive
logical API call budget, not a monetary cap). Optional PDF path, model and
bootstrap settings must match the Dataflow job; see the workflow.
The workflow runs daily or on manual dispatch; it is skipped without these
settings. Use immutable, versioned instructions and configure provider
spending limits independently. No deployment or credentials are created by
this code change.

The input JSON schema is:

    {
      "schema": 1,
      "data_kind": "reviewed_fictional",
      "approved": true,
      "reviewer_ids": ["reviewer-a", "reviewer-b"],
      "reviewed_at_us": 1780000000000000,
      "development": {"label_kind": "reviewed_fictional", "fixture_version": "...", "cases": [...]},
      "holdout": {"label_kind": "reviewed_fictional", "fixture_version": "...", "cases": [...]}
    }

Replace the illustrative timestamp with actual review time in epoch
microseconds. Cases use the compatibility fixture format. A trusted review
pipeline must deliver new, independently reviewed, fictional batches. The
job requires at least 30 positive-label cases in EACH split, at most 100
cases per split and at most 30 candidates per case. Review must be within
30 days. The source IDs and interview fingerprints of each holdout are
reserved durably BEFORE paid calls, so crashes and re-labeling cannot cause
repeated search on the same source cases. Use new fictional subjects, do
not relabel or paraphrase old holdouts, and do not upload private customer
answers. A reviewer field is an assertion from the trusted feed, not proof
of independent review. Missing or already consumed input makes no update.

The evaluator automatically publishes only after reviewed-provider evaluation
and a transaction comparing the exact incumbent and raw revision.
`MATCHING_POLICY_EXPERIMENTS` contains aggregate audit data;
`MATCHING_POLICY_USED_HOLDOUTS` contains server-only consumption markers.
Client reads and writes are denied. Production IAM, retention and monitoring
must be configured separately. An unsuccessful job keeps the incumbent;
an expired policy falls back to baseline. It is not a production rollout:
validate actual provider, GCP/Pinecone, policy-change and failure recovery
behavior in staging first. Offline pair counts are cost proxies, not
observed latency or spend.

**Online operational optimisation.** Pinecone upsert, fetch and retired-vector
deletion requests now use independent per-worker feedback controllers. They
compare full batches (upsert: 10/25/50; fetch/delete: 20/50/100), track rolling
per-item latency and failure rate, periodically explore safe alternatives and
reduce the request cap temporarily after a failure. Tail work is not split
for exploration. Every actual item is processed once per attempt; errors
still propagate to the durable retry logic. No synthetic traffic is added.
Learning state is local to the worker process (not shared or persistent across
restarts); batch-size distributions and failure counters are exported to
Beam metrics. These are throughput heuristics, not measured global optima.

**Scope of learnable parameters:** current automatic controls cover refresh
interval, eight ranking/inference parameters and three online vector-operation
batch sizes. Remaining parser/embedding/cross-encoder model selection,
question prioritization, context length, cache TTLs and confidence calibration
require distinct evaluators or operational telemetry
before automatic changes are justified. Derive structural counts from
authoritative question definitions rather than optimize them. Verification,
consent, privacy, age/reciprocity, lease/transaction correctness, capacity
and spending caps, and promotion safety bounds must not be relaxed by the
optimizer. Review these with the privacy and safety owners. The current
percentage is a heuristic, not an outcome probability.

### Adaptive model selection and inference

Policy schema v2 pins the model, reasoning effort, temperature and completion
limit along with the four scoring parameters. Approved rerankers are
gpt-6-luna and gpt-6.1-terra. Effort can be none/low/medium, temperature is
varied only for effort none (0–0.7), and completion tokens are bounded
to 1024–8192. The parser and bootstrap reranker now use gpt-6-luna,
since GPT-3.5 Turbo was retired October 23, 2026 and GPT-4o mini is
scheduled to shut down January 14, 2027
(https://developers.openai.com/api/docs/deprecations).
The new extraction recipe invalidates old embeddings/caches on reconciliation;
the v1 policy falls back to the v2 bootstrap until revalidated. This does
not migrate unrelated legacy summarization or Gemini question models.

The daily tuner evaluates adjacent configurations on a fresh reviewed
fictional development/holdout split. Its memoization keys include inference
settings and replay usage metadata. Provider failures/truncated/invalid
results cannot count as valid scores. Failed challengers cannot replace
the incumbent; budget exhaustion or incumbent failure aborts the experiment.
Promotion and revalidation require complete reranker usage measurements.
A candidate may qualify with a 20% reduction in measured request time or
estimated uncached cost without quality regression. Both splits must satisfy
the ranking gates and a maximum of twice the reference estimated reranker
cost and 1.5 times its summed request duration. These are initial safeguards,
not optimized limits. The standard uncached rate catalogue is dated
2026-12-14; estimates omit retry costs and cache, region and tier adjustments.
No customer data is used for experiments; provider selection remains within
the explicit same-provider catalogue. Ranking labels do not establish the
quality or privacy of generated follow-up questions. These require separate
validation before customer rollout.

The scheduled job and runtime use aligned bootstrap settings. Optional
MATCHING_TUNER_RERANK_MODEL, MATCHING_TUNER_RERANK_EFFORT,
MATCHING_TUNER_RERANK_TEMPERATURE and MATCHING_TUNER_RERANK_MAX_TOKENS
must match the Dataflow configuration. The updated defaults are a migration
decision, not an empirically validated optimum. Actual provider access,
usage, output contracts and cloud rollout still require staging testing.

### Adaptive interview context and embedding spaces

Schema v3 keeps the learned values from an unexpired compatible v2 policy.
The initial embedding model is `text-embedding-3-large`. The initial reranker
sees all answered questions. On reviewed fictional data the tuner compares
full context with 2, 4, 8, 16 or 32 complete answers per participant. It ranks
questions separately for each side by the strongest absolute retrieval
evidence for that pair. The cross-encoder always receives the full interviews.

The same evaluation compares `text-embedding-3-small` and `text-embedding-3-large`
under the existing call budget. Each arm builds its fictional catalogue in its
own model space. Reports estimate embedding and reranking charges from
provider token counts. These estimates exclude parser charges, vector
storage, service retries and the one-time cost of rebuilding the live catalogue.

Deploy the v3 worker and retire older consumers before enabling the v3 tuner.
A promoted embedding change makes enrolled profiles due for reconciliation.
The worker rebuilds vectors from the authoritative answers and reuses only
generations with the same embedding recipe. The small model's 1,536 components
are zero-padded for the existing 3,072-dimensional index. During migration,
an eligible user's refresh retries while a current candidate still uses the
previous space. Existing published rankings can therefore remain visible
until reconciliation finishes. Eligibility revocations can still clear a
user's matches during migration. Policy expiration or revocation uses the
same rebuild path back to the deployment model.

### DLQ persistence contract

The active streaming graph sends tagged failures to `WriteToDLQFn`. Each JSON
record under `--dlq_gcs_path` contains only the processing stage and a UTC
timestamp. In-memory Beam elements can still carry private input for processing.
Do not persist the original failed element, provider response or traceback.
Retry from the authoritative source using the original event ID.

The active transforms log fixed operation descriptions. The debug transform
reports the configured stage and element type. Shadow interval analysis reports
aggregate timing metrics. The log privacy tests exercise synthetic provider
failures and check logging calls in transforms and utilities. They cannot establish
what third-party SDKs, hosted logging agents or infrastructure will record.
Check those separately before staging.

### Generate Test Profiles

Generate test profile data:

```bash
python scripts/create_test_profiles.py
```

### Simulate Streaming Updates

To test the streaming pipeline with simulated profile updates:

```bash
python scripts/simulate_streaming_updates.py
```

## Monitoring

Monitor your Dataflow jobs through the Google Cloud Console:

1. Go to the Dataflow section in GCP Console
2. Select your project
3. View pipeline metrics, logs, and execution graphs
4. Use Cloud Monitoring to create alerts for pipeline errors

## Security

This module accesses sensitive information (API keys, etc.) using Google Secret Manager. Ensure your deployment has proper IAM permissions to access these secrets.

## Contributing

When modifying the pipelines:

1. Test changes locally using DirectRunner
2. Update requirements.txt if adding dependencies
3. Update the Dockerfile if configuration changes are needed
4. Re-deploy the flex templates using the deployment script
5. Test on a small dataset before processing production data

## License

This Dataflow module is part of the Marriage AI Platform and is subject to the same licensing terms as specified in the root-level LICENSE file. 