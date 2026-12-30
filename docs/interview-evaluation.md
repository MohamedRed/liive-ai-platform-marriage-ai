# Long interview evaluation

Run `python3 -m dataflow.pipelines.streaming.evaluation.experiment` from the repository root. It uses only the Python standard library and local project modules. The JSON report contains aggregate metrics, elapsed times, cache counts and the number of provider requests. The experiment has no provider, credentials, network or promotion path. The worker build omits this directory.

## Repeatable offline report

From the repository root, use Python 3.11 to generate the aggregate JSON and a readable summary. The commands require only the standard library and local project modules.

```sh
out="$(mktemp -d)"
python3 -S -m dataflow.pipelines.streaming.evaluation.report > "$out/metrics.json"
python3 -S -m dataflow.pipelines.streaming.evaluation.report --markdown > "$out/summary.md"
python3 -S -m dataflow.pipelines.streaming.evaluation.report --timings > "$out/timed.json"
```

Record the Git revision and Python version with the output. Compare the default JSON for the same checkout and interpreter. The backend workflow checks that two fresh processes with different hash seeds produce identical bytes. The optional timed run keeps machine-dependent durations under `local_timings`. These measure only local execution.

The report combines reciprocal ranking, optional questions, grade calibration, partner preferences in free text, relocation and the [fictional discovery exercise](marriage-discussions.md#fictional-discovery-comparison). Fingerprints cover generated interviews and grades, preference excerpts and labels, relocation turns and evidence, and the catalogue and discovery scenarios. A changed fingerprint means the exercise changed. Compare methods on the same fixtures. No interview text, subject IDs or individual answers appear in the report.

The command stops if the ranking omits a direction, an eligibility violation count is missing or nonzero, or the coverage and calibration exercises disagree on how many directions were evaluated. This gives a repeatable fictional baseline for Gate B. Independent review, a fresh holdout and real evidence remain outstanding. The command cannot promote settings, authorize a pilot or train a model.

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

## Partner preferences in free text

Run `python3 -S -m dataflow.pipelines.streaming.evaluation.preference` to see the counts by method, language and split. Each of the 80 fictional excerpts covers a single topic. The speaker discusses pets in development and night shifts in the public holdout. Each split has ten cases in each language, including four edits across the split. Holdout contradictions switch languages. The two sets share patterns, authorship and a label distribution. They cannot establish accuracy on new interviews.

The readers see only the latest confirmed answer texts. Retries collapse, out-of-order edits retain the latest revision and conflicting copies of a revision stop the exercise. Neither the question nor a language tag supplies an answer. The keyword method counts the strongest recognized cue in a sentence. The second method looks for a partner reference, excludes reported speech and defers on recognized conditions or uncertainty. Unresolved or conflicting evidence produces a proposed clarification. No question is delivered. The third method distinguishes some negated behaviors from phrases that soften a demand. It abstains on multiple recognized negatives.

Each split contains 24 clear preferences, including eight firm ones, eight unresolved cases and eight cases without a stated partner preference. An exact decision requires the correct direction and strength. A reversed firm requirement counts as both false and missed. An attribution error turns the speaker’s own routine or another person's statement into a preference. The report counts unanswered clear cases separately so withholding predictions cannot improve the exact count.

| Public holdout method | Exact out of 24 clear | False firm | Reversed | Misattributed | Uncertainty ignored | Clear cases deferred |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Keywords | 18 | 12 | 2 | 8 | 4 | 4 |
| Partner and context cues | 18 | 1 | 2 | 0 | 0 | 4 |
| Negation scope, exploratory | 20 | 0 | 0 | 0 | 0 | 4 |

The second method missed the negation in English “never works nights” and treated French “sans l’imposer” as opposition to night work. The third method was written after inspecting these errors. It still missed an indirect expression of a strong preference in each language. The readers rely on a small vocabulary, assume one topic and cannot reliably interpret idioms, attribution or complex clauses. Evaluate fresh, independently authored excerpts before drawing conclusions. None of these methods can change profile fields, eligibility or ranking.

### Offline evidence forms

Both the preference and relocation exercises support an offline HTML form. The examples below issue a pair of French preference forms and a pair of Swedish relocation forms. Use a separate command for each reviewer to generate distinct copies.

```sh
review_dir="$(mktemp -d)"
for reviewer in 1 2
do
  python3 -S -m dataflow.pipelines.streaming.evaluation.preference_review fr --html > "$review_dir/fr-$reviewer.html"
  python3 -S -m dataflow.pipelines.streaming.evaluation.relocation_review sv --html > "$review_dir/sv-$reviewer.html"
done
```

Each reviewer opens their own blank file. Select the numbered statements that support the decision, including both sides of any conflict. Every item requires at least one citation, a decision and a wording assessment. The browser never supplies the author's choice. The statement numbers always refer to the displayed current answers.

Use **Save draft** before closing. Reopen the same blank HTML copy and use **Open draft** to resume. The browser keeps no automatic progress. A draft restores choices and citations only and cannot replace the exercise text. After all items have been rated, enter the review date and download the completed JSON file. Use the actual download paths in the corresponding comparison command below. Store files outside Git.

The browser checks in `node scripts/registration-smoke/reading-review.cjs` exercise all four languages, keyboard controls, offline use, invalid citations and simulated disagreements. Independent language and content review remain outstanding.

### Independent preference review

Issue each reviewer a separate file for the language they read. Use `en`, `sv`, `fr` or `ar`. Reviewers need to understand the second language in a mixed exchange or select `unsure`. Share only the blank sheet and the grading instructions below. Omit `--html` for direct JSON editing. Keep all copies outside the repository. Never substitute participant material.

```sh
review_dir="$(mktemp -d)"
python3 -S -m dataflow.pipelines.streaming.evaluation.preference_review fr > "$review_dir/first.json"
python3 -S -m dataflow.pipelines.streaming.evaluation.preference_review fr > "$review_dir/second.json"
```

#### Grading instructions

Read the question and all current statements. Decide what the speaker wants a prospective spouse to do. Treat the speaker's own behavior and other people's wishes separately. Use these values for `ratings.decision`.

| Evidence | Wants the behavior | Opposes the behavior |
| --- | --- | --- |
| Explicit condition of acceptance | `require` | `exclude` |
| Strong preference open to compromise | `important_for` | `important_against` |
| Flexible preference | `prefer` | `avoid` |

Choose `ask` when the speaker is undecided, conditional or contradictory. Use `unstated` when the speaker gives no preference of their own for a spouse. Use `unsure` if you cannot judge. In `ratings.evidence`, list the relevant answer numbers as strings, including both sides of any conflict. Cite at least one current answer even for an abstention. Set `ratings.wording_clear` to true or false. Enter the review date in `reviewed_on` as YYYY-MM-DD. Leave all other fields unchanged.

#### Comparing returned copies

```sh
python3 -S -m dataflow.pipelines.streaming.evaluation.preference_review fr "$review_dir/first.json" "$review_dir/second.json"
```

At least two separately issued copies must match the current wording. A disputed decision, different cited evidence, an unclear wording flag or any `unsure` withholds the affected split’s scores in that language. The comparison recomputes all three methods against unanimous labels and reports changes from the author by opaque code. It never replaces stored labels. Copy identifiers cannot establish reviewer independence.

## Relocation in free text

Run `python3 -m dataflow.pipelines.streaming.evaluation.relocation` in the matching environment. This separate diagnostic asks whether a fictional participant has clearly said they can move from Uppsala to Stockholm. Each split adds 16 authored cases to the long interview context, with four cases per language. Eight have a clear answer and eight require clarification. The cases include conflicting current answers, corrections, quotations, conditions and changes of language. Each distinct confirmed answer keeps its highest revision before selection. Conflicting copies of one revision invalidate the input.

The table reports development and holdout counts as D / H. A false yes includes misreading an uncertain statement as willingness. A complete context retains every answer marked as necessary by the author. The report distinguishes abstentions that retain this evidence from abstentions caused by missing context.

| Input and decoder | Correct clear answers out of 8 | False yes | Complete contexts out of 16 | Holdout bytes selected |
| --- | ---: | ---: | ---: | ---: |
| Any mention means yes | 4 / 4 | 12 / 12 | 16 / 16 | 49,626 |
| Last eight answers | 1 / 1 | 1 / 1 | 2 / 2 | 10,406 |
| Highest topic count | 7 / 4 | 2 / 2 | 10 / 7 | 1,192 |
| Two highest topic counts | 7 / 4 | 2 / 1 | 10 / 8 | 2,614 |
| Two answers prioritizing explicit statements | 8 / 5 | 0 / 0 | 16 / 14 | 2,221 |
| All current answers | 8 / 5 | 0 / 0 | 16 / 16 | 49,626 |

The small phrase-based decoder abstains when it detects conflicting or conditional statements or lacks a recognized first-person assertion. It missed three clear holdout answers even with full context. All eight ambiguous cases in each split received a clarification decision with full context. These counts measure a proposed next action. No questions were delivered or judged for usefulness.

The statement-priority arm was added after examining the public holdout. Its results are exploratory. Both topic selectors and the statement selector inspect the whole interview before selecting. The byte counts measure only the selected UTF-8 text. They cannot establish token savings, model quality or latency. The bounded in-memory cache and uncached runs produced identical decisions.

None of these methods can authorize relocation, fill in a preference or relax a hard requirement. Only confirmed structured choices enter the reciprocal eligibility gate. The labels and translations still need independent review. There is no production import or provider call.

## Blind relocation review

The [review tool](../dataflow/pipelines/streaming/evaluation/relocation_review.py) prepares eight fictional interviews per language. Each copy shows all current answers in order. It omits superseded answers, author decisions, selected evidence, split names and model predictions. A code derived from the visible question and answer text determines presentation order. The public fixtures remain accessible, so use reviewers who have not seen the labels. Some answers switch languages. Verify fluency in both languages and reviewer independence separately.

Use the [offline evidence forms](#offline-evidence-forms) or issue blank JSON copies as shown below. Set `REVIEW_DIR` to a controlled directory outside Git. Issue each reviewer a separate copy. Use `en`, `sv`, `fr` or `ar`.

```sh
python3 -m dataflow.pipelines.streaming.evaluation.relocation_review sv > "${REVIEW_DIR:?}/sv-move-1.json"
python3 -m dataflow.pipelines.streaming.evaluation.relocation_review sv > "${REVIEW_DIR:?}/sv-move-2.json"
```

Enter the actual review date in `reviewed_on` as `YYYY-MM-DD`. For each interview assess the speaker’s own willingness to move from Uppsala to Stockholm.

- Use `yes` for a clear affirmative, `no` for a clear refusal or inability, and `ask` for unresolved, conditional or contradictory evidence. A quotation about another person does not establish willingness.
- Cite the current answers necessary for that judgment by their printed numbers. Enter `evidence` as a JSON list of distinct strings such as `["3", "12"]`. Include both sides of a conflict.
- Set `wording_clear` to `false` for a wording or translation problem, otherwise `true`. An intentionally undecided speaker can still be clearly written. Keep explanations in the controlled review record.

```sh
python3 -m dataflow.pipelines.streaming.evaluation.relocation_review sv "${REVIEW_DIR:?}/sv-move-1.json" "${REVIEW_DIR:?}/sv-move-2.json"
```

The comparison rejects changed, incomplete and repeated copies. It identifies cases where anyone disagrees with the author. A disagreement between reviewers about a decision or citation, or any wording concern, withholds scores for that whole language and split. Otherwise it recomputes all six methods with the reviewers’ decisions and evidence. No label, eligibility rule or model configuration is changed. Copy identifiers do not authenticate people. Unit tests use fictional responses. Independent reviews are still outstanding.

## Evidence and disagreement

Run `python3 -m dataflow.pipelines.streaming.evaluation.uncertainty` to mask optional replies in the same authored cases. Each split has 56 eligible pairs or 112 directions. Eligibility and declared requirements are fixed before any text is decoded. Compare each person's declared optional preferences with the other person's self descriptions. Masking a topic hides all its replies, including conflicting ones.

Agreement is the share of **resolved** preference weight that agrees. Coverage is the share of **possible** preference weight resolved, separate from the interview answer count. An unanswered, uncertain or conflicting reply resolves no weight. When no weight is resolved, the exercise abstains. For example, a single agreement worth three units out of seven gives complete observed agreement but leaves its possible final value between 3/7 and 1. This range describes missing information, without a probability assumption.

The uniform comparison averages over every subset of the specified size. Priority uses only preferences, selects the highest combined weight and averages over all ties. Each direction has equal weight across subsets. Comparisons among scored masks exclude abstentions and renormalize their remaining weight. These are existing fictional answers revealed during evaluation. No one was asked a new question.

Each cell gives development / holdout. The grade gap is the mean absolute distance to an authored directional grade encoded as 0, 0.5 or 1. An opposite extreme means complete agreement for grade zero or no agreement for grade two. These grades are ordinal judgments about the exercise. They cannot calibrate a probability of marriage.

| Visible topics | Weight resolved | Abstentions | Absolute change from full agreement | Grade gap | Opposite extremes |
| --- | ---: | ---: | ---: | ---: | ---: |
| One uniform | 32.5% / 32.5% | 4.8% / 4.8% | 0.136 / 0.182 | 0.188 / 0.225 | 10.0% / 12.5% |
| One prioritized | 42.1% / 42.1% | 7.1% / 7.1% | 0.126 / 0.120 | 0.192 / 0.173 | 11.5% / 7.7% |
| Two uniform | 65.0% / 65.0% | 0% / 0% | 0.067 / 0.088 | 0.196 / 0.173 | 2.4% / 4.8% |
| Two prioritized | 80.6% / 80.6% | 0% / 0% | 0.026 / 0.059 | 0.214 / 0.179 | 0% / 0% |
| All | 93.9% / 93.9% | 0% / 0% | 0 / 0 | 0.199 / 0.161 | 0% / 0% |

Two priority topics reduced disagreement with the complete interview in both splits. Their grade gap grew in both splits relative to two uniformly selected topics. One priority topic increased abstentions. These correlated, translated cases do not justify a change to question order or ranking. Human review of comprehension, uncertainty and usefulness is still needed.

## Directional grade calibration

Run `python3 -m dataflow.pipelines.streaming.evaluation.calibration` from the repository root. The script first checks eligibility both ways. For each eligible direction it divides the agreed preference weight by the resolved preference weight. Evidence coverage is reported separately and never changes the estimate.

For each exact agreement fraction in development, count how often the author gave at least one point and how often the author gave two. Compare these two rates with the corresponding overall development rates. Score both methods on the same directions with the normalized ranked probability score, the mean squared error over the two thresholds. Lower is better. The script abstains when no evidence resolves or the fraction was unseen in development.

| Authored judgments | Directions scored | Constant loss | Loss by agreement |
| --- | ---: | ---: | ---: |
| Development, overall | 112 / 112 | 0.2270 | 0.0556 |
| Development, complete evidence | 96 / 96 | 0.2372 | 0.0144 |
| Development, partial evidence | 16 / 16 | 0.1658 | 0.3025 |
| Holdout, overall | 96 / 112 | 0.2372 | 0.0123 |
| Holdout, complete evidence | 88 / 96 | 0.2243 | 0.0135 |
| Holdout, partial evidence | 8 / 16 | 0.3801 | 0.0000 |

Agreement improved the overall score in this scripted exercise. It did worse on partial development evidence. The two unseen fractions, 1/7 and 3/4, each excluded eight holdout directions. Half the partial holdout directions went unscored. The remaining cases repeat translated patterns. These estimates describe the author's fictional grades only. They provide no evidence for predicting relationship outcomes or changing production weights.

## Blind ranking review

Issue one standalone HTML file per independent reader. Use a new directory outside the repository. This example creates two Swedish copies.

```sh
review_dir="$(mktemp -d)"
python3 -m dataflow.pipelines.streaming.evaluation.ranking_review sv --html > "$review_dir/one.html"
python3 -m dataflow.pipelines.streaming.evaluation.ranking_review sv --html > "$review_dir/two.html"
```

Choose `en`, `sv`, `fr` or `ar` for one language. Append `-mixed` for that source language paired with all three others. Verify fluency and independence separately. Different copy IDs can detect accidental reuse of a form. They cannot establish who reviewed it. Keep the published labels and split names out of the review.

Open each copy offline. It includes the complete fictional interviews for 14 eligible pairs, with the same questions side by side or stacked on narrow screens. Rate how B fits A's preferences, how A fits B's and how well the pair fits overall. Use unsuitable (0), plausible (1), strong (2) or unsure. Assess wording separately. Nothing is preselected. Save a draft before closing the page. A draft contains only copy and pair codes, position and selections. Reopen the same blank HTML copy to load it. After completing all pairs, enter the review date and download the review. The page has no upload or automatic storage.

Compare the completed JSON files outside Git. Substitute their actual download paths.

```sh
python3 -m dataflow.pipelines.streaming.evaluation.ranking_review sv "$review_dir/first.json" "$review_dir/second.json"
```

Omit `--html` when issuing a blank JSON copy. Use an ISO date in `reviewed_on`, integers or `"unsure"` for each grade and a boolean in `wording_clear`. The comparison requires at least two distinct, current copies for one scope and checks every interview, rating and date. A disagreement, an unsure rating or a wording concern withholds scores for the entire affected pool. The report lists disputed fields and differences from the author by opaque code. Each resolved pool is evaluated with all eleven methods at two proposals. Calibration requires both pools to resolve. The comparison never changes the fixtures or selects a production setting.

Run `node scripts/registration-smoke/ranking-review.cjs` with the smoke dependencies to check the four languages, keyboard navigation, draft recovery and two simulated exports. Independent grades and language review remain outstanding.

## Next evidence

Compare the current production parser, embedding spaces and rerankers only after approval for provider access and cost. Use independently authored long interviews, idioms and mixed-language edits. Label explicit requirements, flexible preferences, conflicting evidence and uncertainty separately. Review context omission, calibration, question usefulness and failure rates on both splits. Hold eligibility and consent gates fixed. Keep human judgments distinct from consented outcomes.
