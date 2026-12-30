"""Human-readable companion to the full offline evaluation JSON."""
from .cases import SPLITS

RANKING = {
    "word": "Word counts", "trigram": "Character trigrams",
    "one_way": "One direction", "structured": "Both directions",
    "equal_weight": "Both, equal weights", "uncached": "Both, uncached",
    **{f"context_{n}": f"Limit of {n} answers" for n in (4, 8, 16, 32)},
    "rerank_word_top_3": "Rerank first three by word similarity",
}
MOVES = {
    "mention": "Any mention means yes", "recent_eight": "Last eight answers",
    "topic_one": "One topic match", "topic_two": "Two topic matches",
    "claims_two": "Prioritize statements, limit two", "all_current": "All current answers",
}
QUESTIONS = {
    "uniform_1": "One uniform", "priority_1": "One prioritized", "uniform_2": "Two uniform",
    "priority_2": "Two prioritized", "all": "All available",
}


def _fmt(value):
    return "Unavailable" if value is None else f"{value:.3f}"


def _table(headers, rows):
    yield "| " + " | ".join(headers) + " |"
    yield "| --- |" + " ---: |" * (len(headers) - 1)
    for row in rows:
        yield "| " + " | ".join(str(cell) for cell in row) + " |"
    yield ""


def _ranks(ranking):
    for arm, name in RANKING.items():
        scores = [ranking[split]["arms"][arm]["metrics"] for split in SPLITS]
        ndcg = [_fmt(s["mutual"]["ndcg_at_k"]) for s in scores]
        precision = [_fmt(scores[1][d]["precision_at_k"]) for d in ("forward", "reverse", "mutual")]
        yield [name, *ndcg, *precision, _fmt(scores[1]["mutual"]["recall_at_k"])]


def _questions(data):
    for key, name in QUESTIONS.items():
        def pair(metric):
            return " / ".join(_fmt(data[split][key][metric]) for split in SPLITS)
        yield [name, pair("mean_weight_resolved"), pair("abstention_share"),
               pair("mean_absolute_grade_gap_when_scored")]


def _losses(data):
    for split in SPLITS:
        for field in ("complete_evidence", "partial_evidence", "overall"):
            stats = data[split][field]
            yield [split.capitalize() + ", " + field.replace("_", " "),
                   f"{stats['compared']} of {stats['directions']}",
                   stats["unseen_agreement"], stats["no_agreement_evidence"],
                   _fmt(stats["constant_loss"]), _fmt(stats["agreement_loss"])]


def _moves(data):
    for key, name in MOVES.items():
        def pair(metric):
            return " / ".join(str(data[split][key][metric]) for split in SPLITS)
        yield [name, pair("cases"), pair("complete_contexts"), pair("correct_decisions"),
               pair("false_willing"), pair("questions")]


def _preferences(data):
    for key, name in (("keywords", "Keywords"), ("scoped", "Partner and context cues"),
                      ("negation", "Negation scope, exploratory")):
        for split in SPLITS:
            row = data[split][key]
            yield [name, split.capitalize(), f"{row['correct_decisions']} of {row['clear']}",
                   row["false_firm"], row["missed_firm"], row["polarity_errors"],
                   row["misattributed"], row["resolved_uncertainty"], row["unnecessary_questions"]]


def _discovery(data):
    for key, name in (("joint", "Joint"), ("paired", "Separate")):
        row = data[key]
        yield [name, row["nominations"], row["additional_distinct_topics"],
               row["repeated_within_scene"], row["retrieval_calls"]]


def _summary(report):
    ranks = report["ranking"]
    k = ranks["k"]
    yield "# Just Married offline evaluation\n"
    yield ("All interviews and scenarios are fictional. The public development and holdout sets share "
           "translated patterns. Independent review is pending. No provider requests or charges occurred. "
           "These results cannot authorize a rollout, training or a change to ranking.\n")
    yield "## Reciprocal ranking\n"
    for split in SPLITS:
        pool = ranks[split]
        yield (f"- {split.capitalize()} covered {pool['case_count']} pools and {pool['judgments']} "
               "candidate judgments. Retrieval and ranking had zero hard eligibility violations.")
    yield (f"\nRanking metrics use up to {k} proposals per person. NDCG measures how well the order follows the mutual "
           "grades. Higher is better. Precision counts relevant proposals per available slot. Recall measures "
           "the share of all relevant candidates included. Both use the holdout below. Forward measures "
           "how B fits A’s preferences. Reverse measures how A fits B’s.\n")
    yield from _table(["Method", "Development NDCG", "Holdout NDCG", "Forward precision", "Reverse precision",
                       "Mutual precision", "Mutual recall"], _ranks(ranks))
    yield "## Optional questions\n"
    yield ("Each cell shows development / holdout. Coverage measures how much preference weight was resolved. "
           "The grade gap compares agreement with the author's directional grade scaled to zero through one. "
           "Only scored directions contribute to that gap.\n")
    yield from _table(["Topics", "Coverage", "Abstention share", "Average absolute grade gap"],
                      _questions(report["uncertainty"]))
    yield "## Directional grade calibration\n"
    yield ("Compare a constant development rate with rates at exactly matching agreement levels. Lower loss "
           "is better. Both methods score the same directions. The labels describe the exercise only. "
           "No marriage outcomes were modeled.\n")
    yield from _table(["Group", "Scored", "Unseen agreement", "Missing evidence", "Constant loss",
                       "Agreement loss"], _losses(report["calibration"]))
    yield "## Partner preferences in free text\n"
    yield ("Each split has 40 excerpts. An exact match needs both the intended direction and the strength. "
           "A reversed requirement counts as both a false and a missed requirement. Attribution errors count "
           "decisions based on the speaker’s own habits or someone else’s view. The last method was added "
           "after inspecting the holdout. These readers cannot set preferences.\n")
    yield from _table(["Method", "Split", "Exact on clear cases", "False firm", "Missed firm", "Reversed",
                       "Attribution errors", "Uncertainty ignored", "Unneeded questions"],
                      _preferences(report["preferences"]))
    yield "## Relocation language\n"
    yield ("Each cell shows development / holdout counts. A false yes assumes willingness without support. "
           "Questions are proposed clarifications. The two-statement method was added after examining the "
           "public holdout. Only confirmed structured choices can establish relocation eligibility.\n")
    yield from _table(["Method", "Cases", "Complete contexts", "Correct yes or no", "False yes", "Questions"],
                      _moves(report["relocation"]))
    yield "## Fictional household discussions\n"
    yield ("The same local retrieval model considered both perspectives together or separately. "
           "Cultural usefulness and safety still require independent review.\n")
    yield from _table(["Perspectives", "Nominations", "New topics", "Repeats within scenes", "Retrievals"],
                      _discovery(report["discovery"]))
    yield ("The companion JSON contains fixture fingerprints, language breakdowns, denominators, "
           "cache statistics and clarification measures. See docs/interview-evaluation.md for the method.")


def markdown(report):
    return "\n".join(_summary(report))
