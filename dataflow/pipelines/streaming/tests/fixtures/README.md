# Matching evaluation fixture

This dataset is entirely fictional. Its ranked IDs are authored examples, not
outputs from the matching model. Passing CI verifies metric implementation only.

For actual evaluation, construct consented or fictional profile pairs reviewed
independently by qualified reviewers, with separate hard eligibility labels and
graded compatibility judgments. Use distinct training and holdout cohorts, and
keep unknown/unjudged candidates separate from negative judgments. Capture
retrieval and final ranking from the same evaluation snapshot. Do not commit
real interview text or identifying information to the repository.

Run from the repository root:

    python3 -m dataflow.pipelines.streaming.scripts.evaluate_matching dataflow/pipelines/streaming/tests/fixtures/matching_evaluation.json --k 5

The CLI fails on final hard-exclusion violations. Other metrics are descriptive
until meaningful baselines and release thresholds are established. Recall and
nDCG exclude cases with no positive labels and report their denominators.
Precision uses k as its denominator, penalizing short lists. These metrics
measure agreement with labels, not probability of marriage success.

## Long interview diagnostics

The [multilingual experiment](../../../../../docs/interview-evaluation.md) adds longer cases with explicit requirements, directional judgments, corrections and conflicting evidence. Its synthetic results cannot enter the automatic tuner.

## Production-stage compatibility benchmark

`compatibility_benchmark.json` contains 24 invented profiles, five isolated
candidate pools, and 19 directional source/candidate judgments, including
11 hard exclusions. These are diagnostic expectations authored for this
fixture, not independently reviewed compatibility labels or observed outcomes.

The runner uses the production worker's `build_vectors`, `retrieve`, and
`rank` methods. Its storage adapter is an isolated in-memory exact cosine
index, not Pinecone. It compares scoreboard-only ordering with final
reranking on the same shortlist, reports retrieval and ranking metrics,
counts explicit textual conflicts at rank one, and records statement-vector,
query, reranked-pair, and timing diagnostics. It never feeds expected grades
to a model. Both retrieval and final hard-exclusion violations fail the run.

### Credential-free regression (default)

From the repository root, with the streaming Python dependencies installed:

    python3 -m dataflow.pipelines.streaming.scripts.run_compatibility_benchmark

The default parser, embeddings, cross-encoder, and reranker are deterministic
lexical test doubles. The result tests the integration contract; it is not a
measurement of AI compatibility intelligence. This mode runs in CI.

### Optional actual model experiment

After configuring OPENAI_API_KEY locally, explicitly opt in to provider calls
and provide a local UTF-8 text copy of the production ranking instructions:

    python3 -m dataflow.pipelines.streaming.scripts.run_compatibility_benchmark --provider-models --instructions-file /path/to/ranking-instructions.txt

This mode invokes the configured production parsing and embedding methods,
loads the production cross-encoder locally, and uses the selected JSON-capable
reranking model (default gpt-6-luna). It incurs API costs and may download
model weights. The only profile content sent is the bundled fictional
fixture. Keep credentials and real user content out of the repository.
The instructions hash and model identifiers are included in the report.
This mode requires working model/provider access and is not run in CI.

Flags --k, --top-k, --rerank-top-n, --preference-weight, --attribute-weight,
and --rerank-model allow controlled experiments. Compare like-for-like fixture,
model and instruction versions, and retain a separate holdout set before
tuning weights. The exact cosine adapter does not validate Pinecone ANN
quality, live scheduling, distributed state, or cloud performance. Five
synthetic cases are a starting diagnostic, not a generalization benchmark.

## Offline configuration experiments

The original five cases are the development fixture; the distinct
`compatibility_holdout.json` adds 5 authored cases and 27 invented profiles.
The harness tests 11 fixed, one-factor-at-a-time configurations on development
(weighting, retrieval depth and reranking shortlist). A candidate must not
degrade recall, retrieval recall, precision, nDCG or textual conflicts at rank
one. It needs a reduction in conflicts, a 0.02 absolute quality gain, or a
20% reduction in reranked pairs without quality loss. Any observed hard
exclusion violation blocks the experiment. Only the reference baseline and
the chosen candidate are run on holdout. No second-best search on holdout.
These conservative thresholds are initial engineering choices.

    python3 -m dataflow.pipelines.streaming.scripts.compare_matching_configurations

This is an integration comparison using lexical doubles. For actual provider
models, explicitly opt in with credentials, local ranking instructions, and
a positive model-call budget:

    python3 -m dataflow.pipelines.streaming.scripts.compare_matching_configurations --provider-models --instructions-file /path/to/ranking-instructions.txt --max-model-calls 500

The limit is logical parser/embedding/reranker invocations, not dollars,
tokens, network retries, or local cross-encoder inference. Exact repeated
model requests are memoized in memory within each split to control cost and
share stochastic samples. Nothing is persisted to cloud storage. Failures
abort the experiment, rather than being treated as bad candidate labels.
A report with `candidate_for_independent_validation` is an offline hypothesis,
not permission to change production. Both fixtures are visible and authored;
the holdout is disjoint but not a genuinely blinded, independently labeled
test set. Obtain independent labels and new held-out cases, and repeat actual
model runs before choosing live parameters.

## Continuous matching parameter optimisation

See the streaming `dataflow/README.md` policy section for the scheduled
reviewed-fixture workflow. The tiny committed diagnostic fixtures cannot
authorize a live parameter update. The job evaluates real models against
fresh, approved, independently reviewed fictional profiles and compares
bounded neighbors of the currently effective configuration. No customer
answers are loaded from Firestore by the evaluator.

The scheduled v2 optimiser additionally compares approved model IDs, reasoning effort, non-reasoning temperature and completion-token limits, using real provider usage metadata. The committed synthetic smoke fixtures cannot authorize promotion.
