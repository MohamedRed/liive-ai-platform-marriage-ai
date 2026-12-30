"""Retrieve current-generation evidence and rerank eligible interview pairs."""

import math
import time

from .eligibility import build_pinecone_hard_filter
from .live_refresh_vectors import NAMESPACE
from .scoring import calculate_weighted_match_score, calculate_candidate_compatibility_score
from ..utils.incremental_refresh import retrieval_context, query_vector_and_key, QUERY_CACHE_TTL_SECONDS
from ..utils.matching_policy import parameters_for_claim
from ..utils.model_inference import INFERENCE_FIELDS
from ..utils.profile_context import profile_text, pair_context

MAX_HITS_PER_CANDIDATE = 1000
MAX_TOTAL_HITS = 10000


def candidate_hit_is_current(metadata, candidate_id, candidate):
    return (
        metadata.get("user_id") == candidate_id
        and metadata.get("generation_id") == candidate["active"]["generationId"]
    )


def summarize_evidence(evidence):
    """Deduplicate retries by the two immutable vector IDs and match type."""
    unique = {}
    for hit in evidence:
        key = (hit["sourceVectorId"], hit["targetVectorId"], hit["matchType"])
        unique[key] = hit
    rows = [unique[k] for k in sorted(unique)]
    if len(rows) > MAX_HITS_PER_CANDIDATE:
        raise RuntimeError("Pilot evidence document limit exceeded")
    total = sum(row["weightedScore"] for row in rows)
    return {
        "score": calculate_candidate_compatibility_score(total, len(rows)),
        "evidenceCount": len(rows),
        "totalEvidenceScore": total,
        "evidence": rows,
    }


class RefreshRanking:
    def retrieve_eligible(self, claim, rows, eligible, parameters):
        claim["source_vector_questions"] = {vid: metadata["original_question_id"] for vid, _, metadata in rows}
        generations = sorted(c["active"]["generationId"] for c in eligible.values())
        context = retrieval_context(
            eligible, index=self.args.pinecone_index, namespace=NAMESPACE,
            model=parameters["embedding_model"], top_k=parameters["top_k"], preference_weight=parameters["preference_weight"],
            attribute_weight=parameters["attribute_weight"],
        )
        claim["retrieval_context"] = context
        claim["query_cache"] = []
        cached_queries = {}
        if rows and generations:
            try:
                cached_queries = self.store.read_query_cache(claim["user"], context, int(time.time()))
            except Exception:
                self.query_cache_read_errors.inc()
        hits = {}
        total_hits = 0
        ordinals = {}
        for identifier, embedding, metadata in rows:
            self.heartbeat(claim)
            if not generations:
                break
            facet = metadata["facet"]
            question_id = metadata["original_question_id"]
            ordinal = ordinals.get(question_id, 0)
            ordinals[question_id] = ordinal + 1
            targets = [("preference", "AP"), ("attribute", "AA")] if facet == "attribute" else [("attribute", "PA")]
            filters = []
            for target, match_type in targets:
                query_filter = build_pinecone_hard_filter(metadata, target)
                query_filter["generation_id"] = {"$in": generations}
                filters.append((match_type, query_filter))
            query_vector, key = query_vector_and_key(embedding, metadata, ordinal, filters)
            cached = cached_queries.get(key)
            now = int(time.time())
            if cached is not None and (
                not 0 <= now - cached["queriedAt"] <= QUERY_CACHE_TTL_SECONDS
                or any(
                    hit["candidateId"] not in eligible
                    or hit["targetVectorId"] not in eligible[hit["candidateId"]]["active"]["vectorIds"]
                    or hit["matchType"] not in {kind for kind, _ in filters}
                    for hit in cached["hits"]
                )
            ):
                cached = None
            if cached is not None:
                self.query_cache_hits.inc()
                # Keep the original timestamp: reuse never extends the TTL.
                queried_at, statement_hits = cached["queriedAt"], cached["hits"]
            else:
                self.query_cache_misses.inc()
                queried_at = now
                unique_hits = {}
                for match_type, query_filter in filters:
                    response = self.index.query(
                        namespace=NAMESPACE, vector=query_vector, filter=query_filter,
                        top_k=parameters["top_k"], include_metadata=True,
                    )
                    self.queries.inc()
                    for match in response.matches or []:
                        target_metadata = match.metadata or {}
                        user = target_metadata.get("user_id")
                        candidate = eligible.get(user)
                        if candidate is None or not candidate_hit_is_current(target_metadata, user, candidate):
                            continue
                        if match.id not in candidate["active"]["vectorIds"]:
                            continue
                        weight = calculate_weighted_match_score(
                            match.score, match_type,
                            parameters["preference_weight"], parameters["attribute_weight"],
                        )
                        if weight is None or not math.isfinite(weight):
                            raise RuntimeError("Invalid vector evidence score")
                        unique_hits[(user, match.id, match_type)] = {
                            "candidateId": user, "targetVectorId": match.id,
                            "matchType": match_type, "weightedScore": weight,
                        }
                statement_hits = list(unique_hits.values())
            # Remap evidence to this generation's immutable source ID.
            for hit in statement_hits:
                total_hits += 1
                if total_hits > MAX_TOTAL_HITS:
                    raise RuntimeError("Adaptive pilot total evidence limit exceeded")
                hits.setdefault(hit["candidateId"], []).append({
                    "sourceVectorId": identifier,
                    "targetVectorId": hit["targetVectorId"],
                    "matchType": hit["matchType"], "weightedScore": hit["weightedScore"],
                })
            claim["query_cache"].append({
                "key": key, "sourceVectorId": identifier,
                "queriedAt": queried_at, "hitCount": len(statement_hits),
            })
        evidence = {
            user: {
                **summarize_evidence(rows),
                "candidateGenerationId": eligible[user]["active"]["generationId"],
                "candidateSourceVersions": eligible[user]["source"]["versions"],
            }
            for user, rows in hits.items()
        }
        return evidence, eligible

    def rank(self, claim, evidence, candidates):
        source = claim["source"]
        parameters = parameters_for_claim(claim, self.args)
        ordered = sorted(evidence, key=lambda u: (-evidence[u]["score"], u))[:parameters["rerank_top_n"]]
        if not ordered:
            return []
        source_text = profile_text(source)
        pairs = [[source_text, profile_text(candidates[user]["source"])] for user in ordered]
        scores = self.cross.cross_encoder_model.predict(pairs, show_progress_bar=False)
        if len(scores) != len(ordered):
            raise RuntimeError("Cross-encoder result count mismatch")
        matches = []
        claim["rerank_measurements"] = []
        for user, pair, cross_score in zip(ordered, pairs, scores):
            self.heartbeat(claim)
            if not math.isfinite(float(cross_score)):
                raise RuntimeError("Invalid cross-encoder score")
            if parameters["rerank_context_answers"]:
                pair = pair_context(source, candidates[user], claim["source_vector_questions"],
                                    evidence[user]["evidence"], parameters["rerank_context_answers"])
            ai_score, questions, error = self.reranker._get_compatibility_score_and_questions(
                pair[0], pair[1], cross_encoder_score=float(cross_score),
                scoreboard_score=evidence[user]["score"],
                **{key: parameters[key] for key in INFERENCE_FIELDS},
            )
            if error or not math.isfinite(ai_score):
                raise RuntimeError("Compatibility reranking failed")
            measured = getattr(self.reranker, "last_request_metrics", None)
            if isinstance(measured, dict):
                claim["rerank_measurements"].append(dict(measured))
                self.rerank_input_tokens.update(measured["input_tokens"])
                self.rerank_output_tokens.update(measured["output_tokens"])
                self.rerank_request_ms.update(round(measured["elapsed_seconds"] * 1000))
            else:
                self.rerank_missing_usage.inc()
            # Only source-facing generic reasons are retained; the original
            # rationale may disclose a potential partner's private answer.
            questions = [
                {"question": q["question"], "section": q["section"],
                 "rationale": "Explore compatibility with a potential match."}
                for q in questions
            ]
            matches.append({
                "id": user, "ai_score": ai_score,
                "scoreboard_score": evidence[user]["score"],
                "cross_encoder_score": float(cross_score),
                "suggested_questions": questions,
                "candidateVectorGeneration": evidence[user]["candidateGenerationId"],
            })
        return sorted(matches, key=lambda m: (-m["ai_score"], m["id"]))
