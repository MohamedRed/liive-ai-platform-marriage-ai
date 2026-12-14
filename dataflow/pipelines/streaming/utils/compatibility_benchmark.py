"""Run the production matching stages without cloud storage or vector writes.

Only fictional inputs belong here. The default lexical doubles test the
integration contract; provider mode uses actual model methods and sends the
fictional text to OpenAI. The vector service is an exact cosine substitute,
not a benchmark of Pinecone ANN accuracy, concurrency or latency.
"""

from __future__ import annotations

import hashlib
import math
import re
import struct
import time
from types import SimpleNamespace

from .matching_evaluation import evaluate_case, evaluate_dataset
from .matching_policy import CROSS_ENCODER_MODEL
from .model_inference import DEFAULT_RERANK_MODEL, DEFAULT_EFFORT, DEFAULT_TEMPERATURE, DEFAULT_MAX_TOKENS
from ..transforms.eligibility import is_profile_matchable, verification_is_verified
from ..transforms.live_refresh_worker import LiveRefreshWorker, NAMESPACE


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


def lexical_vector(text):
    """Deterministic hashed bag of words, deliberately not a compatibility model."""
    result = [0.0] * 256
    for token in re.findall(r"\w+", text.lower()):
        bucket = int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "little") % len(result)
        result[bucket] += 1.0
    return result


def smoke_models():
    return SimpleNamespace(
        parser=SimpleNamespace(_get_statements_from_llm=lambda question, answer: [{
            "facet": "preference" if "potential spouse" in question else "attribute",
            "statement_text": answer,
        }]),
        embedder=SimpleNamespace(_get_embedding=lexical_vector),
        cross=SimpleNamespace(cross_encoder_model=SimpleNamespace(
            predict=lambda pairs, **kwargs: [cosine(lexical_vector(a), lexical_vector(b)) for a, b in pairs]
        )),
        reranker=SimpleNamespace(_get_compatibility_score_and_questions=lambda a, b, *,
                                 cross_encoder_score, scoreboard_score, **kwargs: (
            100 * (0.5 * cross_encoder_score + 0.5 * scoreboard_score), [], None
        )),
        model_info={"mode": "lexical_smoke_doubles"},
    )


def provider_models(instructions, rerank_model, *, api_key=None):
    """Instantiate production model methods with local instructions, no cloud setup."""
    import openai
    from sentence_transformers import CrossEncoder
    from ..common import config
    from ..transforms.answer_parsing import ParseAnswerStatementsDoFn
    from ..transforms.embedding import GenerateStatementEmbeddingsDoFn
    from ..transforms.reranking import RerankMatchesDoFn

    if not instructions.strip():
        raise ValueError("Local reranker instructions are required")
    client = openai.OpenAI(api_key=api_key, timeout=60, max_retries=1)
    parser = ParseAnswerStatementsDoFn("offline-benchmark")
    parser.client = client
    embedder = GenerateStatementEmbeddingsDoFn("offline-benchmark")
    embedder.client = client
    model = CROSS_ENCODER_MODEL
    cross = SimpleNamespace(cross_encoder_model=CrossEncoder(model))
    reranker = RerankMatchesDoFn("offline-benchmark", "", "", "", model_name=rerank_model)
    reranker.openai_client = client
    reranker.ai_instructions = instructions
    return SimpleNamespace(parser=parser, embedder=embedder, cross=cross, reranker=reranker,
        model_info={"mode": "provider_models", "parser": config.ANSWER_PARSING_MODEL_NAME,
                    "embedding": config.STATEMENT_EMBEDDING_MODEL_NAME,
                    "cross_encoder": model, "reranker": rerank_model,
                    "instructions_sha256": hashlib.sha256(instructions.encode()).hexdigest()})


def source_snapshot(record):
    user = record["id"]
    profile, identity, wali = record["profile"], record["identity"], record["wali"]
    if profile.get("id") != user:
        raise ValueError("Profile ID mismatch")
    return {
        "user": user, "profile": profile, "identity": identity, "wali": wali,
        "questions": record["questions"], "versions": [f"{user}-fixture-v1"] * 4,
        "eligible": bool(is_profile_matchable(profile) and verification_is_verified(identity)
                         and verification_is_verified(wali)),
    }


def validate_fixture(fixture):
    if fixture.get("label_kind") not in ("synthetic", "reviewed_fictional") or not fixture.get("fixture_version"):
        raise ValueError("This runner requires explicitly fictional fixtures")
    cases = fixture["cases"]
    if not isinstance(cases, list) or not cases:
        raise ValueError("Expected nonempty case list")
    seen = set()
    for case in cases:
        if case["id"] in seen:
            raise ValueError("Duplicate case ID")
        seen.add(case["id"])
        ids = [row["id"] for row in case["candidates"]]
        if len(ids) != len(set(ids)) or case["source"]["id"] in ids:
            raise ValueError("Duplicate or self candidate")
        if set(ids) != case["grades"].keys():
            raise ValueError("Each candidate must have an explicit label")
        evaluate_case({"grades": case["grades"], "blocked": case["blocked"],
                       "retrieved": [], "ranked": []})
        conflicts = case.get("explicit_conflicts", [])
        if len(conflicts) != len(set(conflicts)) or any(
            uid not in case["grades"] or case["grades"][uid] != 0 or uid in case["blocked"]
            for uid in conflicts
        ):
            raise ValueError("Invalid textual-conflict labels")
        for record in [case["source"], *case["candidates"]]:
            source_snapshot(record)


def run_benchmark(fixture, models, *, k=3, top_k=20, rerank_top_n=10,
                  preference_weight=1.0, attribute_weight=0.4,
                  rerank_model=None, rerank_effort=DEFAULT_EFFORT,
                  rerank_temperature=DEFAULT_TEMPERATURE, rerank_max_tokens=DEFAULT_MAX_TOKENS):
    """Run build_vectors, retrieve and rank without supplying relevance labels."""
    validate_fixture(fixture)
    if any(type(v) is not int or v <= 0 for v in (k, top_k, rerank_top_n)):
        raise ValueError("Ranking limits must be positive integers")
    if any(not math.isfinite(v) or not 0 <= v <= 1
           for v in (preference_weight, attribute_weight)):
        raise ValueError("Evidence weights must be in [0,1]")
    results, baseline_cases, final_cases = [], [], []
    for case in fixture["cases"]:
        started = time.perf_counter()
        args = SimpleNamespace(project="offline-benchmark", pinecone_index="exact-cosine",
            top_k=top_k, rerank_top_n=rerank_top_n,
            weight_preference_fulfillment=preference_weight,
            weight_attribute_similarity=attribute_weight,
            adaptive_rerank_model=rerank_model or models.model_info.get("reranker", DEFAULT_RERANK_MODEL),
            adaptive_rerank_effort=rerank_effort, adaptive_rerank_temperature=rerank_temperature,
            adaptive_rerank_max_tokens=rerank_max_tokens)
        worker = LiveRefreshWorker(args, None)
        worker.store, worker.index = LocalStore(), ExactCosineIndex()
        worker.heartbeat = lambda *args, **kwargs: None
        worker.parser, worker.embedder = models.parser, models.embedder
        worker.cross, worker.reranker = models.cross, models.reranker
        records = [case["source"], *case["candidates"]]
        active = {}
        claims = {}
        for record in records:
            source = source_snapshot(record)
            user = source["user"]
            claim = {"user": user, "attempt_id": f"fixture-{user}", "source": source}
            rows = worker.build_vectors(claim)
            ids = [row[0] for row in rows]
            manifest = {"generationId": claim["attempt_id"], "vectorIds": ids,
                        "sourceVersions": source["versions"], "eligible": source["eligible"]}
            active[user] = {"active": manifest, "source": source}
            claims[user] = claim

        user = case["source"]["id"]
        candidates = {uid: row for uid, row in active.items()
                      if uid != user and row["active"]["eligible"]}
        claim = claims[user]
        source_rows = worker.load_vectors(active[user]["active"])
        if not claim["source"]["eligible"]:
            raise ValueError("Benchmark source must be eligible")
        evidence, eligible = worker.retrieve(claim, source_rows, candidates)
        matches = worker.rank(claim, evidence, eligible)
        retrieved = sorted(evidence, key=lambda uid: (-evidence[uid]["score"], uid))
        baseline = retrieved[:rerank_top_n]
        final = [match["id"] for match in matches]
        if set(final) != set(baseline):
            raise RuntimeError("Reranker changed the candidate shortlist")

        # Only this evaluation step uses the fixture's expected outcomes.
        labels = {"grades": case["grades"], "blocked": case["blocked"], "retrieved": retrieved}
        baseline_case = {**labels, "ranked": baseline}
        final_case = {**labels, "ranked": final}
        baseline_cases.append(baseline_case)
        final_cases.append(final_case)
        conflicts = set(case.get("explicit_conflicts", []))
        results.append({
            "id": case["id"], "retrieved": retrieved, "scoreboard_ranked": baseline,
            "ranked": final, "expected_hard_exclusions": case["blocked"],
            "expected_textual_conflicts": sorted(conflicts),
            "scoreboard_metrics": evaluate_case(baseline_case, k),
            "final_metrics": evaluate_case(final_case, k),
            "scoreboard_conflict_at_1": bool(baseline and baseline[0] in conflicts),
            "final_conflict_at_1": bool(final and final[0] in conflicts),
            "statement_vectors": len(worker.index.vectors),
            "vector_queries": worker.index.query_count,
            "reranked_pairs": len(matches),
            "rerank_measurements": claim.get("rerank_measurements", []),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        })
    return {
        "label_kind": fixture["label_kind"], "fixture_version": fixture["fixture_version"],
        "models": models.model_info, "vector_backend": "in_memory_exact_cosine",
        "configuration": {"k": k, "top_k": top_k, "rerank_top_n": rerank_top_n,
                          "preference_weight": preference_weight, "attribute_weight": attribute_weight,
                          "rerank_model": rerank_model or models.model_info.get("reranker", DEFAULT_RERANK_MODEL),
                          "rerank_effort": rerank_effort, "rerank_temperature": rerank_temperature,
                          "rerank_max_tokens": rerank_max_tokens},
        "scoreboard": evaluate_dataset(baseline_cases, k),
        "final": evaluate_dataset(final_cases, k),
        "scoreboard_conflict_at_1_cases": sum(r["scoreboard_conflict_at_1"] for r in results),
        "final_conflict_at_1_cases": sum(r["final_conflict_at_1"] for r in results),
        "cases": results,
    }
