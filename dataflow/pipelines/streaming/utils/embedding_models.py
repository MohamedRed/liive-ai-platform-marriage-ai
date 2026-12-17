"""Approved embedding spaces and their representation in the pilot vector index."""

import math

from ..common.config import STATEMENT_EMBEDDING_MODEL_NAME

# Standard input USD per million tokens, from the OpenAI model catalogue.
# https://developers.openai.com/api/docs/models/text-embedding-3-small
EMBEDDING_MODELS = {
    "text-embedding-3-large": (3072, 0.13),
    "text-embedding-3-small": (1536, 0.02),
}
INDEX_DIMENSIONS = EMBEDDING_MODELS[STATEMENT_EMBEDDING_MODEL_NAME][0]


def indexed_embedding(response, model):
    dimensions, _ = EMBEDDING_MODELS[model]
    if response.model != model or len(response.data) != 1:
        raise ValueError("Unexpected embedding model or response count")
    vector = response.data[0].embedding
    if len(vector) != dimensions or not all(math.isfinite(value) for value in vector):
        raise ValueError("Invalid embedding vector")
    # Trailing zeros preserve cosine similarity within a model. The generation
    # fence separately ensures two different models are never compared.
    return list(vector) + [0.0] * (INDEX_DIMENSIONS - dimensions)


def embedding_usage(response, model, seconds):
    tokens = getattr(getattr(response, "usage", None), "prompt_tokens", None)
    if type(tokens) is not int or tokens <= 0 or not math.isfinite(seconds) or seconds < 0:
        return None
    return {"input_tokens": tokens, "elapsed_seconds": seconds, "served_model": model,
            "estimated_usd": tokens * EMBEDDING_MODELS[model][1] / 1_000_000}
