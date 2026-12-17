"""Pure adapters for grouped interview inputs and candidate-specific questions."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping


def grouped_candidates(groups):
    """Flatten CoGroupByKey values from candidate-producing branches."""
    result = []
    for group in groups:
        if isinstance(group, (list, tuple)):
            for item in group:
                if isinstance(item, dict):
                    text = item.get("text") or item.get("question_text")
                    if isinstance(text, str) and text.strip():
                        result.append(item)
    return result


def history_records(history):
    """Normalize a Q&A map, retaining document question IDs, or a legacy list."""
    if isinstance(history, Mapping):
        return [
            {**qa, "id": qa.get("id") or qa_id}
            for qa_id, qa in history.items()
            if isinstance(qa, dict)
        ]
    if isinstance(history, (list, tuple)):
        return [qa for qa in history if isinstance(qa, dict)]
    return []


def grouped_history(groups):
    """Read grouped Q&A maps; preserve history without mutating source records."""
    return [qa for group in groups for qa in history_records(group)]


def answered_question_ids(history):
    return {
        question_id
        for qa in history_records(history)
        if isinstance(question_id := (qa.get("id") or qa.get("questionId")), str)
        and question_id
    }


def top_match_question(user_id, reranking_data):
    """Adapt the first valid suggestion from the top reranked match."""
    if not isinstance(reranking_data, dict):
        return None
    matches = reranking_data.get("matches")
    if not isinstance(matches, list) or not matches or not isinstance(matches[0], dict):
        return None
    match = matches[0]
    match_id = match.get("id") or match.get("match_id")
    questions = match.get("suggested_questions")
    if not isinstance(match_id, str) or not match_id or not isinstance(questions, list):
        return None
    for suggestion in questions:
        text = suggestion.get("question") if isinstance(suggestion, dict) else suggestion
        if not isinstance(text, str) or not text.strip():
            continue
        text = text.strip()
        # Stable across retries; no raw candidate ID in the user-facing suggestion ID.
        identity = json.dumps([user_id, match_id, text], ensure_ascii=False)
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        candidate = {
            "id": f"L5_{digest}",
            "question_text": text,
            "text": text,
            "layer": 5,
            "reasoning": "Explore compatibility with a potential match.",
            "candidate_source": "reranking_top_match_suggestion",
        }
        if isinstance(suggestion, dict):
            section = suggestion.get("section")
            if isinstance(section, str) and section.strip():
                candidate["section"] = section.strip()
        return candidate
    return None
