"""Exact cosine vector index and isolated storage for fictional benchmarks."""

import math
import struct
from types import SimpleNamespace

from ..transforms.live_refresh_vectors import NAMESPACE


def _float32(values):
    return list(struct.unpack(f"<{len(values)}f", struct.pack(f"<{len(values)}f", *values)))


def cosine(left, right):
    if len(left) != len(right) or not left:
        raise ValueError("Vector dimensions differ or are empty")
    norm = math.sqrt(sum(x*x for x in left) * sum(y*y for y in right))
    return sum(x*y for x, y in zip(left, right)) / norm if norm else 0.0


def matches_filter(metadata, filters):
    """Support only the operators used by the live matching code; fail closed."""
    for key, expected in filters.items():
        actual = metadata.get(key)
        if isinstance(expected, dict):
            if len(expected) != 1:
                raise ValueError("Unexpected vector filter")
            operator, value = next(iter(expected.items()))
            if operator == "$ne":
                if actual == value:
                    return False
            elif operator == "$in":
                if not isinstance(value, list):
                    raise ValueError("Expected a list in $in")
                actual_values = actual if isinstance(actual, list) else [actual]
                if not any(item in value for item in actual_values):
                    return False
            else:
                raise ValueError(f"Unsupported vector filter operator: {operator}")
        elif actual != expected:
            return False
    return True


class ExactCosineIndex:
    """Minimal local vector-service adapter for the real retrieval method."""

    def __init__(self):
        self.vectors = {}
        self.query_count = 0

    def upsert(self, *, vectors, namespace, timeout=None):
        if namespace != NAMESPACE:
            raise ValueError("Unexpected benchmark namespace")
        for identifier, values, metadata in vectors:
            packed = _float32(values)
            if not packed or any(not math.isfinite(v) for v in packed):
                raise ValueError("Invalid vector")
            if identifier in self.vectors:
                raise ValueError("Unexpected duplicate generation ID")
            self.vectors[identifier] = SimpleNamespace(
                values=packed, metadata=dict(metadata)
            )

    def fetch(self, *, ids, namespace):
        if namespace != NAMESPACE:
            raise ValueError("Unexpected benchmark namespace")
        return SimpleNamespace(vectors={
            identifier: self.vectors[identifier] for identifier in ids if identifier in self.vectors
        })

    def query(self, *, namespace, vector, filter, top_k, include_metadata):
        if namespace != NAMESPACE or not include_metadata or top_k < 1:
            raise ValueError("Unexpected query parameters")
        self.query_count += 1
        scored = [
            SimpleNamespace(id=identifier, score=cosine(vector, item.values),
                            metadata=dict(item.metadata))
            for identifier, item in self.vectors.items()
            if matches_filter(item.metadata, filter)
        ]
        return SimpleNamespace(matches=sorted(scored, key=lambda m: (-m.score, m.id))[:top_k])


class LocalStore:
    """No Firestore credentials, writes, retries or shared cache in this harness."""

    def __init__(self):
        self.registered = {}

    def register_vectors(self, claim, ids):
        key = claim["attempt_id"]
        if key in self.registered or len(ids) != len(set(ids)):
            raise ValueError("Duplicate vector registration")
        self.registered[key] = list(ids)

    def read_query_cache(self, user, context, now_seconds):
        return {}
