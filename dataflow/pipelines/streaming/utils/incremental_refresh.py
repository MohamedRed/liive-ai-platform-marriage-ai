"""Pure helpers for generation-local reuse of unchanged answer computations.

Fingerprints are server-only identifiers scoped to a user's question, not
anonymization. They must not be logged or exposed to clients.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct

from ..common import config

# Bump when changing parsing instructions, segmentation schema or embedding
# input formatting; model names are included separately in the recipe.
ANSWER_PIPELINE_REVISION = "answer-statements-v2"


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def embedding_recipe(model=config.STATEMENT_EMBEDDING_MODEL_NAME):
    return digest([
        ANSWER_PIPELINE_REVISION, config.ANSWER_PARSING_MODEL_NAME,
        config.ANSWER_PARSING_REASONING_EFFORT, config.ANSWER_PARSING_TEMPERATURE,
        config.ANSWER_PARSING_MAX_COMPLETION_TOKENS, model,
    ])


def answer_fingerprint(user, question_id, question, answer, *, model=config.STATEMENT_EMBEDDING_MODEL_NAME):
    return digest([embedding_recipe(model), user, question_id, question, answer])


def previous_answer_entries(manifest, *, model=config.STATEMENT_EMBEDDING_MODEL_NAME):
    """Index only a complete compatible manifest; old schemas are cache misses."""
    if not manifest.get("eligible") or manifest.get("embeddingRecipe") != embedding_recipe(model):
        return {}
    entries = manifest.get("answerCache")
    manifest_ids = manifest.get("vectorIds")
    if (not isinstance(entries, list) or not isinstance(manifest_ids, list)
            or any(not isinstance(i, str) for i in manifest_ids)):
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

# A short lifetime limits reuse of approximate/eventually consistent search results.
QUERY_CACHE_TTL_SECONDS = 300
QUERY_PIPELINE_REVISION = "statement-top-k-v1"


def retrieval_context(candidates, *, index, namespace, top_k, preference_weight, attribute_weight,
                      model=config.STATEMENT_EMBEDDING_MODEL_NAME):
    """Fingerprint the entire eligible search pool, not just previous hits."""
    pool = [
        [user, item["active"]["generationId"], item["source"]["versions"],
         sorted(item["active"]["vectorIds"])]
        for user, item in sorted(candidates.items())
    ]
    return digest([QUERY_PIPELINE_REVISION, embedding_recipe(model), index, namespace,
                   top_k, preference_weight, attribute_weight, pool])


def query_vector_and_key(vector, metadata, ordinal, filters):
    """Use the exact float32 representation sent to the vector service."""
    packed = struct.pack(f"<{len(vector)}f", *vector)
    values = list(struct.unpack(f"<{len(vector)}f", packed))
    key = digest([metadata.get("original_question_id"), metadata["facet"], ordinal,
                  hashlib.sha256(packed).hexdigest(), filters])
    return values, key


def restore_query_cache(header, documents, context, now_seconds):
    """Reconstruct only complete, fresh entries from an immutable published result.

    The per-query hit count detects missing evidence, including partial reads.
    An explicit zero hit count is a cacheable successful empty search.
    """
    if header.get("retrievalContext") != context:
        return {}
    entries = header.get("queryCache")
    if not isinstance(entries, list):
        return {}
    by_vector, seen_keys = {}, set()
    for entry in entries:
        if not isinstance(entry, dict):
            return {}
        key, identifier = entry.get("key"), entry.get("sourceVectorId")
        timestamp, count = entry.get("queriedAt"), entry.get("hitCount")
        if (not isinstance(key, str) or key in seen_keys
                or not isinstance(identifier, str) or identifier in by_vector
                or type(timestamp) is not int or type(count) is not int or count < 0):
            return {}
        seen_keys.add(key)
        by_vector[identifier] = {**entry, "hits": []}
    for candidate_id, document in documents:
        evidence = document.get("evidence")
        if not isinstance(evidence, list):
            return {}
        for hit in evidence:
            if not isinstance(hit, dict):
                return {}
            identifier = hit.get("sourceVectorId")
            if identifier not in by_vector:
                return {}
            score = hit.get("weightedScore")
            if (not isinstance(hit.get("targetVectorId"), str)
                    or hit.get("matchType") not in ("AP", "PA", "AA")
                    or type(score) not in (int, float) or not math.isfinite(score)):
                return {}
            by_vector[identifier]["hits"].append({
                "candidateId": candidate_id,
                "targetVectorId": hit["targetVectorId"],
                "matchType": hit["matchType"],
                "weightedScore": score,
            })
    result = {}
    for entry in by_vector.values():
        if len(entry["hits"]) != entry["hitCount"]:
            continue
        if not 0 <= now_seconds - entry["queriedAt"] <= QUERY_CACHE_TTL_SECONDS:
            continue
        result[entry["key"]] = entry
    return result
