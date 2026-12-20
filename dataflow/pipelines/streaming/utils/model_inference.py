"""Approved, capability-aware OpenAI inference settings.

Model IDs and capability/pricing records are an explicit reviewed catalogue,
not discovered from untrusted model output. Prices below are standard uncached
USD per million tokens as documented on 2026-12-14; estimates exclude retries,
regional/tier and cache adjustments. They are not billing guarantees.
"""

from __future__ import annotations

import math
from numbers import Real

DEFAULT_RERANK_MODEL = "gpt-6-luna"
RERANK_MODELS = {
    "gpt-6-luna": {"input_usd_per_million": 0.10, "output_usd_per_million": 0.50},
    "gpt-6.1-terra": {"input_usd_per_million": 1.00, "output_usd_per_million": 5.00},
}
EFFORTS = ("none", "low", "medium")
DEFAULT_EFFORT = "none"
DEFAULT_TEMPERATURE = 0.3
DEFAULT_MAX_TOKENS = 4096
INFERENCE_FIELDS = ("rerank_model", "rerank_effort", "rerank_temperature", "rerank_max_tokens")


def validate_inference(settings):
    model = settings["rerank_model"]
    effort = settings["rerank_effort"]
    temperature = settings["rerank_temperature"]
    tokens = settings["rerank_max_tokens"]
    if not isinstance(model, str) or model not in RERANK_MODELS:
        raise ValueError("Reranker model not in approved catalogue")
    if effort not in EFFORTS:
        raise ValueError("Unapproved reasoning effort")
    if isinstance(temperature, bool) or not isinstance(temperature, Real) or not math.isfinite(temperature) or not 0 <= temperature <= 0.7:
        raise ValueError("Reranker temperature outside approved bounds")
    if type(tokens) is not int or not 1024 <= tokens <= 8192:
        raise ValueError("Reranker completion limit outside approved bounds")
    return {"rerank_model": model, "rerank_effort": effort,
            "rerank_temperature": float(temperature), "rerank_max_tokens": tokens}


def chat_parameters(settings):
    """A model may reason OR use temperature; never send both together."""
    settings = validate_inference(settings)
    result = {"model": settings["rerank_model"], "reasoning_effort": settings["rerank_effort"],
              "max_completion_tokens": settings["rerank_max_tokens"]}
    if settings["rerank_effort"] == "none":
        result["temperature"] = settings["rerank_temperature"]
    return result


def usage_record(response, requested_model, elapsed_seconds):
    """Read actual token counters. Missing metadata remains unknown."""
    usage = getattr(response, "usage", None)
    prompt_tokens = getattr(usage, "prompt_tokens", None)
    completion_tokens = getattr(usage, "completion_tokens", None)
    if (
        requested_model not in RERANK_MODELS
        or type(prompt_tokens) is not int or prompt_tokens < 0
        or type(completion_tokens) is not int or completion_tokens < 0
        or not math.isfinite(elapsed_seconds) or elapsed_seconds < 0
    ):
        return None
    served = getattr(response, "model", None)
    if not isinstance(served, str) or not (served == requested_model or served.startswith(requested_model + "-")):
        return None
    rates = RERANK_MODELS[requested_model]
    cost = (prompt_tokens * rates["input_usd_per_million"]
            + completion_tokens * rates["output_usd_per_million"]) / 1_000_000
    return {"requested_model": requested_model,
            "served_model": served,
            "input_tokens": prompt_tokens, "output_tokens": completion_tokens,
            "elapsed_seconds": elapsed_seconds, "estimated_uncached_usd": cost}
