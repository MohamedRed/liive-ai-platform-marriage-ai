"""Pure helpers for generation-local reuse of unchanged answer computations.

Fingerprints are server-only identifiers scoped to a user's question, not
anonymization. They must not be logged or exposed to clients.
"""

from __future__ import annotations

import hashlib
import json

from ..common import config

# Bump when changing parsing instructions, segmentation schema or embedding
# input formatting; model names are included separately in the recipe.
ANSWER_PIPELINE_REVISION = "answer-statements-v1"


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def embedding_recipe():
    return digest([
        ANSWER_PIPELINE_REVISION, config.ANSWER_PARSING_MODEL_NAME,
        config.STATEMENT_EMBEDDING_MODEL_NAME,
    ])


def answer_fingerprint(user, question_id, question, answer):
    return digest([embedding_recipe(), user, question_id, question, answer])


def previous_answer_entries(manifest):
    """Index only a complete compatible manifest; old schemas are cache misses."""
    if not manifest.get("eligible") or manifest.get("embeddingRecipe") != embedding_recipe():
        return {}
    entries = manifest.get("answerCache")
    manifest_ids = manifest.get("vectorIds")
    if not isinstance(entries, list) or not isinstance(manifest_ids, list):
        return {}
    indexed, seen = {}, set()
    for entry in entries:
        if not isinstance(entry, dict):
            return {}
        question_id = entry.get("questionId")
        fingerprint = entry.get("fingerprint")
        ids = entry.get("vectorIds")
        if (not isinstance(question_id, str) or question_id in indexed
                or not isinstance(fingerprint, str) or len(fingerprint) != 64
                or not isinstance(ids, list) or any(not isinstance(i, str) for i in ids)
                or len(ids) != len(set(ids)) or seen.intersection(ids)):
            return {}
        seen.update(ids)
        indexed[question_id] = entry
    if len(manifest_ids) != len(seen) or set(manifest_ids) != seen:
        return {}
    return indexed
