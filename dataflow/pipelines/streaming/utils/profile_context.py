"""Render complete interview answers for a single reranking request."""

CONTEXT_ANSWER_LIMITS = (0, 2, 4, 8, 16, 32)


def profile_text(source, priorities=None, limit=0):
    answers = [(qid, qa) for qid, qa in sorted(source["questions"].items())
               if isinstance(qa, dict) and isinstance(qa.get("answer"), str) and qa["answer"].strip()]
    if limit and len(answers) > limit:
        # Prefer questions supported by this pair's vector evidence. Ties use
        # question ID, and selected answers keep their original presentation order.
        ranked = sorted(answers, key=lambda item: (-priorities.get(item[0], -1), item[0]))
        answers = sorted(ranked[:limit])
    return "\n".join("Q: " + str(qa.get("question") or qid) + "\nA: " + qa["answer"]
                     for qid, qa in answers)


def pair_context(source, candidate, source_questions, hits, limit):
    target_questions = {vid: entry["questionId"] for entry in candidate["active"]["answerCache"]
                        for vid in entry["vectorIds"]}
    source_scores, target_scores = {}, {}
    for hit in hits:
        strength = abs(hit["weightedScore"])
        source_id = source_questions[hit["sourceVectorId"]]
        target_id = target_questions[hit["targetVectorId"]]
        source_scores[source_id] = max(strength, source_scores.get(source_id, 0))
        target_scores[target_id] = max(strength, target_scores.get(target_id, 0))
    return (profile_text(source, source_scores, limit),
            profile_text(candidate["source"], target_scores, limit))
