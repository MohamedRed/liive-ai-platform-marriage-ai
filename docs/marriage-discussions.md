# Marriage discussions in offline review

## Version 1

The [catalogue](../dataflow/pipelines/streaming/evaluation/catalogue) contains 25 original draft questions, each with a follow-up in English, Swedish, French and Arabic. Join the language files to insights by permanent ID and to sources by source key. Every item is proposed. None is authorized for delivery.

The [source registry](../dataflow/pipelines/streaming/evaluation/catalogue/sources.csv) records the scope of each reference. For example, [Quran 42:38](https://legacy.quran.com/42/38) motivates discussion of consultation. The household situations are editorial examples. [1177](https://www.1177.se/Vastmanland/liv--halsa/psykisk-halsa/att-soka-stod-och-hjalp/familjeradgivning) informs discussion of communication. [Konsumentverket](https://www.konsumentverket.se/ekonomi/budgetkalkylen-att-gora-en-budget/) provides Swedish context for budgeting. [Joel et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC7431040/) discuss limitations on predicting change in relationship quality. These prompts offer neither religious rulings nor legal advice. No source establishes the effectiveness of a prompt for predicting marriage.

Run `python3 -m dataflow.pipelines.streaming.evaluation.knowledge` at the repository root to list the review fingerprints. Review each question and follow-up for accuracy, voluntariness, safety, nonjudgmental phrasing and cultural relevance with qualified reviewers for each language. Check sources in context. Record objections, review date and exact fingerprint in a controlled review record. Revisit any changed wording or source. Retire IDs permanently if the concept changes. Bump the version for a new edition.

The offline rehearsal requires both approved status and a matching reviewed digest. The digest includes the version, source, rationale, sensitivity and all four translations. A fingerprint binds the text but does not authenticate a reviewer. No production authority or approval list is configured. Only unit tests simulate approvals.

A session needs explicit opt-in. Private and sensitive topics each require separate permission. A session presents at most three prompts including any explicitly requested follow-up. A skip closes the topic. Changing language keeps history. Fatigue and withdrawal end the session. There is no answer collection or ranking. Before delivery, require authenticated editorial decisions, connect current consent and history across sessions and existing layers, and test each client.

## Fictional discovery comparison

Run `python3 -m dataflow.pipelines.streaming.evaluation.discovery`. Six authored pairs discuss fictional households. A single local TF-IDF retrieval model selects two questions from their joint context or one independently from each perspective. Both arms draw from the same 25 proposals plus eight authored alternatives. Novelty counts distinct additional IDs outside the original catalogue. Semantic overlap still needs review.

| Local condition | Nominations | Additional topics | Repeated IDs | Repeats within a couple | Ordinary / private / sensitive | Retrieval calls |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Joint context | 12 | 7 | 2 | 0 | 5 / 6 / 1 | 6 |
| Separate perspectives | 12 | 6 | 2 | 2 | 5 / 6 / 1 | 12 |

Provider spend was zero. The fixed English examples test the comparison method. They cannot establish the performance or cost of generative spouse simulations. No discovery output is eligible for participant use or training.

For cultural usefulness, give independent reviewers the same shuffled, blinded `review_sheet(exercise())` with both fictional perspectives. Ask whether the question fits this context without imposing a family structure, gender role or cultural norm. Record a boolean per code. Check independence separately. Pass at least two complete sheets to `report` for the proportion of unique scene and question pairs unanimously considered useful. Resolve concerns separately even if the aggregate score is high. No ratings have been collected.

## The last train

This [offline story](../dataflow/pipelines/streaming/evaluation/story/index.html) has three scenes set in Uppsala. The reader considers a visit, learns of a cancellation and then hears about a night shift. The prompts invite reflection as each piece of context arrives. Readers can go back, skip the entire story or read again. No response is requested by the software, scored, saved or sent. This exercise is separate from participant interviews and matching.

Text is the default. All four languages use the same original artwork and the same story across formats. Animation requires pressing play and can be paused or replayed. The silent train arrives in seven seconds. Switching formats or languages stops motion and keeps the current scene.

Run `node scripts/registration-smoke/story.cjs` with the smoke package installed. The check serves the local files through intercepted Chromium requests and tests English, Swedish, French and RTL Arabic. Use `JM_CHROMIUM` for an explicit Chromium binary. No account or server is needed.
