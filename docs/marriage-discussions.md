# Marriage discussions in offline review

## Version 1

The [catalogue](../dataflow/pipelines/streaming/evaluation/catalogue) contains 25 original draft questions, each with a follow-up in English, Swedish, French and Arabic. Join the language files to insights by permanent ID and to sources by source key. Every item is proposed. None is authorized for delivery.

The [source registry](../dataflow/pipelines/streaming/evaluation/catalogue/sources.csv) records the scope of each reference. For example, [Quran 42:38](https://legacy.quran.com/42/38) motivates discussion of consultation. The household situations are editorial examples. [1177](https://www.1177.se/Vastmanland/liv--halsa/psykisk-halsa/att-soka-stod-och-hjalp/familjeradgivning) informs discussion of communication. [Konsumentverket](https://www.konsumentverket.se/ekonomi/budgetkalkylen-att-gora-en-budget/) provides Swedish context for budgeting. [Joel et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC7431040/) discuss limitations on predicting change in relationship quality. These prompts offer neither religious rulings nor legal advice. No source establishes the effectiveness of a prompt for predicting marriage.

Run `python3 -m dataflow.pipelines.streaming.evaluation.knowledge` at the repository root to list the review fingerprints. Review each question and follow-up for accuracy, voluntariness, safety, nonjudgmental phrasing and cultural relevance with qualified reviewers for each language. Check sources in context. Record objections, review date and exact fingerprint in a controlled review record. Revisit any changed wording or source. Retire IDs permanently if the concept changes. Bump the version for a new edition.

The offline rehearsal requires both approved status and a matching reviewed digest. The digest includes the version, source, rationale, sensitivity and all four translations. A fingerprint binds the text but does not authenticate a reviewer. No production authority or approval list is configured. Only unit tests simulate approvals.

A session needs explicit opt-in. Private and sensitive topics each require separate permission. A session presents at most three prompts including any explicitly requested follow-up. A skip closes the topic. Changing language keeps history. Fatigue and withdrawal end the session. There is no answer collection or ranking. Before delivery, require authenticated editorial decisions, connect current consent and history across sessions and existing layers, and test each client.

## Review packets

The [offline review tool](../dataflow/pipelines/streaming/evaluation/review.py) issues a separate blank HTML or JSON copy per reviewer. Keep review files in a controlled directory outside Git. For browser review, set `REVIEW_DIR` to that directory and run the command once per person.

```sh
python3 -S -m dataflow.pipelines.streaming.evaluation.review sv --html > "${REVIEW_DIR:?}/sv-1.html"
python3 -S -m dataflow.pipelines.streaming.evaluation.review sv --html > "${REVIEW_DIR:?}/sv-2.html"
```

Open each file offline. The question, follow-up, controls and guidance use the selected language. The reference details and editorial rationale retain the registered English wording. Source addresses appear as text. The form makes no requests. Check the original references separately before deciding. Choose `discovery` in place of the language for the English fictional household exercise.

Rate each item independently. Leave uncertain fields blank and use **Save draft**. Reopen the original blank HTML copy and use **Open draft** to resume. Drafts contain the copy identifier, position, item identifiers and choices. Closing the page loses unsaved work. Once every field is complete, enter the actual review date and download the review. Compare those completed JSON downloads using their actual paths in the comparison command below. Reusing the same HTML file for two people produces duplicate copies that the comparison rejects.

For reviewers who prefer to work directly in JSON, omit `--html`.

```sh
python3 -m dataflow.pipelines.streaming.evaluation.review sv > "${REVIEW_DIR:?}/sv-1.json"
python3 -m dataflow.pipelines.streaming.evaluation.review sv > "${REVIEW_DIR:?}/sv-2.json"
```

Choose `en`, `sv`, `fr` or `ar` for the catalogue. Review the source in context and read both prompts. Rate source fit, wording, cultural fit, safety, voluntariness and the suitability of the follow-up separately. In each copy set `reviewed_on` to the actual review date in YYYY-MM-DD format and each rating to JSON `true` or `false`. A concern on any criterion receives `false`. Leave an uncertain decision blank for discussion. The comparison rejects incomplete packets. Keep qualifications, identity checks and explanations of concerns in the separate controlled record.

Compare the completed copies for that language together.

```sh
python3 -m dataflow.pipelines.streaming.evaluation.review sv "${REVIEW_DIR:?}/sv-1.json" "${REVIEW_DIR:?}/sv-2.json"
```

For `discovery` use the same commands with separately issued discovery copies. Each anonymous question code binds the exact fictional perspectives and wording. Rate usefulness and safety separately. The comparison keeps safety objections visible even when both reviewers rate an idea useful. Changing the context or prompt invalidates the old sheet.

The comparison lists all objections and disagreements without printing the submitted forms. It requires at least two distinct complete copies for the same scope. Copy identifiers detect reuse of a form. They cannot authenticate a person or establish independence. Resolve disagreements and verify qualifications separately. Run each language independently. No outcome of the comparison can mark a question approved or change an interview.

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

Text is the default. All four languages use the same original artwork and the same story across formats. Animation requires pressing play and can be paused or replayed. The silent train arrives in seven seconds. Switching formats or languages stops motion and keeps the current scene. Motion pauses when the page is hidden or the system starts requesting reduced motion. Returning to the page never starts the train automatically.

Scene changes move keyboard focus to the new heading. Tab reaches the next action. Skip moves focus to Read again without asking the closing question. The browser check exercises these paths with forced colors, reflow at 320 pixels with doubled text size, language changes and right-to-left layout. Screen reader announcements and comprehension still need human review.

Run `node scripts/registration-smoke/story.cjs` with the smoke package installed. The check serves the local files through intercepted Chromium requests and tests English, Swedish, French and RTL Arabic. Use `JM_CHROMIUM` for an explicit Chromium binary. No account or server is needed.
