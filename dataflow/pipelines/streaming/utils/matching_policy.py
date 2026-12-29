"""Versioned, bounded runtime matching configuration.

Defaults are bootstrap values, not learned optima. Invalid, expired, or
incompatible policies automatically resolve to the deployment baseline.
Never make eligibility, consent, isolation, or capacity limits tunable.
"""

from __future__ import annotations

import math
from numbers import Real

from .incremental_refresh import digest, embedding_recipe
from .embedding_models import EMBEDDING_MODELS, STATEMENT_EMBEDDING_MODEL_NAME
from .profile_context import CONTEXT_ANSWER_LIMITS
from .model_inference import (
    DEFAULT_RERANK_MODEL, DEFAULT_EFFORT, DEFAULT_TEMPERATURE, DEFAULT_MAX_TOKENS,
    RERANK_MODELS, EFFORTS, validate_inference,
)

POLICY_SCHEMA = 3
BASELINE = {"top_k": 20, "rerank_top_n": 10, "preference_weight": 1.0,
            "attribute_weight": 0.4, "rerank_model": DEFAULT_RERANK_MODEL,
            "rerank_effort": DEFAULT_EFFORT, "rerank_temperature": DEFAULT_TEMPERATURE,
            "rerank_max_tokens": DEFAULT_MAX_TOKENS, "rerank_context_answers": 0,
            "embedding_model": STATEMENT_EMBEDDING_MODEL_NAME}
MAX_POLICY_AGE_SECONDS = 7 * 24 * 3600
CROSS_ENCODER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def validated_parameters(parameters):
    if not isinstance(parameters, dict) or set(parameters) != set(BASELINE):
        raise ValueError("Invalid matching parameter fields")
    result = {}
    for key, limit in (("top_k", 50), ("rerank_top_n", 20)):
        value = parameters[key]
        if type(value) is not int or not 1 <= value <= limit:
            raise ValueError("Matching parameter outside capacity bounds")
        result[key] = value
    for key, lower in (("preference_weight", 0.1), ("attribute_weight", 0.0)):
        value = parameters[key]
        if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or not lower <= value <= 1.0:
            raise ValueError("Matching weight outside approved bounds")
        result[key] = float(value)
    result.update(validate_inference(parameters))
    limit, model = parameters["rerank_context_answers"], parameters["embedding_model"]
    if type(limit) is not int or limit not in CONTEXT_ANSWER_LIMITS:
        raise ValueError("Unapproved profile context limit")
    if not isinstance(model, str) or model not in EMBEDDING_MODELS:
        raise ValueError("Unapproved embedding model")
    return {**result, "rerank_context_answers": limit, "embedding_model": model}


def defaults_from_args(args=None):
    return validated_parameters({
        "embedding_model": getattr(args, "embedding_model", STATEMENT_EMBEDDING_MODEL_NAME),
        "rerank_context_answers": getattr(args, "rerank_context_answers", 0),
        "top_k": getattr(args, "top_k", BASELINE["top_k"]),
        "rerank_top_n": getattr(args, "rerank_top_n", BASELINE["rerank_top_n"]),
        "preference_weight": getattr(args, "weight_preference_fulfillment", BASELINE["preference_weight"]),
        "attribute_weight": getattr(args, "weight_attribute_similarity", BASELINE["attribute_weight"]),
        "rerank_model": getattr(args, "adaptive_rerank_model", DEFAULT_RERANK_MODEL),
        "rerank_effort": getattr(args, "adaptive_rerank_effort", DEFAULT_EFFORT),
        "rerank_temperature": getattr(args, "adaptive_rerank_temperature", DEFAULT_TEMPERATURE),
        "rerank_max_tokens": getattr(args, "adaptive_rerank_max_tokens", DEFAULT_MAX_TOKENS),
    })


def legacy_parameters(parameters):
    return {key: value for key, value in parameters.items()
            if key not in ("embedding_model", "rerank_context_answers")}


def legacy_runtime_recipe(args=None):
    return digest(["matching-policy-v2", "current-answers-v1", embedding_recipe(), CROSS_ENCODER_MODEL, sorted(RERANK_MODELS),
                   getattr(args, "adaptive_rerank_model", DEFAULT_RERANK_MODEL),
                   getattr(args, "pdf_bucket", ""), getattr(args, "pdf_instructions_path", ""),
                   legacy_parameters(defaults_from_args(args))])


def runtime_recipe(args=None):
    return digest(["matching-policy-v3", legacy_runtime_recipe(args), EMBEDDING_MODELS,
                   CONTEXT_ANSWER_LIMITS, defaults_from_args(args)])


def resolve_policy(document, now_us, *, defaults=None, recipe=None, legacy_recipe=None):
    """Return one immutable effective snapshot for an entire refresh attempt."""
    defaults = validated_parameters(BASELINE if defaults is None else defaults)
    if recipe is None:
        recipe, legacy_recipe = runtime_recipe(), legacy_runtime_recipe()
    parameters, revision, instructions_hash = defaults, 0, None
    if isinstance(document, dict):
        try:
            raw = document["parameters"]
            compatible = document["schema"] == POLICY_SCHEMA and document["runtime_recipe"] == recipe
            if (document["schema"] == 2 and legacy_recipe is not None
                    and document["runtime_recipe"] == legacy_recipe
                    and isinstance(raw, dict) and raw.keys() == legacy_parameters(BASELINE).keys()):
                compatible = True
                raw = {**raw, "embedding_model": STATEMENT_EMBEDDING_MODEL_NAME, "rerank_context_answers": 0}
            candidate = validated_parameters(raw)
            version = document["revision"]
            issued, expires = document["evaluated_at_us"], document["valid_until_us"]
            reviewed = document["reviewed_dataset"]
            instruction_digest = document["instructions_sha256"]
            if (
                compatible
                and document.get("revoked") is not True
                and document["provenance"] == "reviewed_fictional_provider_evaluation"
                and isinstance(reviewed, str) and len(reviewed) == 64
                and all(c in "0123456789abcdef" for c in reviewed)
                and isinstance(instruction_digest, str) and len(instruction_digest) == 64
                and all(c in "0123456789abcdef" for c in instruction_digest)
                and type(version) is int and version > 0
                and type(issued) is int and type(expires) is int
                and issued <= now_us < expires
                and 0 < expires - issued <= MAX_POLICY_AGE_SECONDS * 1_000_000
            ):
                parameters, revision, instructions_hash = candidate, version, instruction_digest
        except (KeyError, ValueError, TypeError):
            pass
    return {"parameters": parameters, "revision": revision, "instructions_sha256": instructions_hash,
            "key": digest([recipe, parameters, revision, instructions_hash])}


def parameters_for_claim(claim, args=None):
    snapshot = claim.get("matching_policy")
    return validated_parameters(snapshot["parameters"]) if snapshot is not None else defaults_from_args(args)


def neighbouring_configurations(parameters):
    """Bounded coordinate search around the current incumbent, not a fixed grid."""
    current = validated_parameters(parameters)
    yield {"name": "baseline", **current}
    seen = {tuple(current.items())}
    temperature_values = (() if current["rerank_effort"] != "none" else
                          (max(0.0, round(current["rerank_temperature"] - 0.15, 4)),
                           min(0.7, round(current["rerank_temperature"] + 0.15, 4))))
    for key, values in (
        ("rerank_context_answers", CONTEXT_ANSWER_LIMITS),
        ("embedding_model", tuple(sorted(EMBEDDING_MODELS))),
        ("rerank_model", tuple(sorted(RERANK_MODELS))),
        ("rerank_effort", EFFORTS),
        ("rerank_temperature", temperature_values),
        ("rerank_max_tokens", (max(1024, current["rerank_max_tokens"] // 2),
                               min(8192, current["rerank_max_tokens"] * 2))),
        ("top_k", (max(1, current["top_k"] // 2), min(50, current["top_k"] * 2))),
        ("rerank_top_n", (max(1, current["rerank_top_n"] - 2), min(20, current["rerank_top_n"] + 2))),
        ("preference_weight", (max(0.1, round(current["preference_weight"] - 0.1, 4)),
                               min(1.0, round(current["preference_weight"] + 0.1, 4)))),
        ("attribute_weight", (max(0.0, round(current["attribute_weight"] - 0.2, 4)),
                              min(1.0, round(current["attribute_weight"] + 0.2, 4)))),
    ):
        for i, value in enumerate(values):
            proposed = validated_parameters({**current, key: value})
            marker = tuple(proposed.items())
            if marker not in seen:
                seen.add(marker)
                yield {"name": f"{key}_{i}", **proposed}
