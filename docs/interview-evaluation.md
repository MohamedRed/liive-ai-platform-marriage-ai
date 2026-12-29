# Long interview evaluation

Run `python3 -m dataflow.pipelines.streaming.evaluation.experiment` from the repository root. It uses only the Python standard library and local project modules. The JSON report contains aggregate metrics, elapsed times, cache counts and the number of provider requests. The experiment has no provider, credentials, network or promotion path. The worker build omits this directory.

## Scope and labels

Version 1 contains two sets of eight fictional source interviews. Each source has 17 candidates, giving 136 judgments per split. Each interview has 36 or 37 complete answers. Each language appears as a source in one same-language and one mixed-language case. The two splits use different topics, questions and IDs. They share a templated response grammar and repeat scenario patterns across languages. The 272 judgments are correlated. They cannot establish performance on real interviews.

The authors assigned forward, reverse and mutual grades separately. Zero means unsuitable in the exercise, one plausible and two strong. No labels describe relationship outcomes. No independent reviewer has approved the labels or translations. The diagnostic holdout is now public in this repository. Use a fresh, independently reviewed holdout for any decision about changing a model.

The experiment starts with synthetic eligibility snapshots. It exercises the production reciprocal gate in both directions, including a reversed age boundary, distance, withdrawal, pause, block, unverified identity and shared wali. It also evaluates three exclusions from **explicit structured requirements** in the fixture. Unknown required evidence is ineligible. These extra declarations are experimental. No production gate or ranking weight changed. A separate test replaces every excluded interview with unreadable data and checks all arms still run.

The controlled decoder recognizes only the complete authored question and answer forms. Unrecognized wording stops the experiment. Contradictory current statements remain unresolved. A corrected answer replaces its earlier revision and carries no penalty. Clarification uses at most two distinct, unskipped topics. Interview coverage is separate from agreement. The weighted arm assigns three units to an important preference and one to a flexible preference. These are hypotheses for comparison.

## Recorded results

All eleven arms returned zero hard violations at retrieval and ranking on both splits. The table reports mutual results at two proposals per person. The JSON also includes directional metrics, language breakdowns, denominators and local timing. Recall counts only relevant judgments. Precision uses two as the denominator even for short lists.

| Arm | Development NDCG | Holdout NDCG | Holdout precision | Holdout recall |
| --- | ---: | ---: | ---: | ---: |
| Word counts | 0.384 | 0.333 | 0.563 | 0.375 |
| Character trigrams | 0.311 | 0.250 | 0.375 | 0.250 |
| Structured, one direction | 0.674 | 0.712 | 0.500 | 0.333 |
| Structured, both directions | 1.000 | 1.000 | 1.000 | 0.667 |
| Both directions, equal weights | 1.000 | 1.000 | 1.000 | 0.667 |
| Four answers per side | 0.898 | 1.000 | 1.000 | 0.667 |
| Eight, sixteen or thirty-two per side | 1.000 | 1.000 | 1.000 | 0.667 |
| Rerank the top three by word overlap | 0.728 | 0.569 | 0.750 | 0.500 |

One-direction scoring reached forward precision 1.00 but reverse precision 0.50 on both splits. Filtering to the three strongest word matches retained 43.75% of relevant development candidates and 50% of relevant holdout candidates. Reranking that shortlist cannot recover the rest. Equal weighting tied preference weighting. The controlled structured results are easy because the response options encode the distinctions used to author the labels. No winner is established for free text, semantic embeddings or production context length.

The bounded cache and uncached structured control produced identical ordered lists. The cache recorded 3,860 hits per split, including repeated authored wording. Timing varies by machine. Provider cost was zero. These results cannot predict live latency, cache lifetime or savings. Topic selection found the 16 scripted clarification targets per split with no duplicates. That measures topic targeting only. Human review of usefulness, wording, sensitivity and fatigue is still required.

## Next evidence

Compare the current production parser, embedding spaces and rerankers only after approval for provider access and cost. Use independently authored long interviews, idioms and mixed-language edits. Label explicit requirements, flexible preferences, conflicting evidence and uncertainty separately. Review context omission, calibration, question usefulness and failure rates on both splits. Hold eligibility and consent gates fixed. Keep human judgments distinct from consented outcomes.
