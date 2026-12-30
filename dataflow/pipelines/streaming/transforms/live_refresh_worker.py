"""Generation-isolated adaptive matching refresh for the initial pilot.

Each attempt consumes the authoritative Q&A snapshot, never the payload of an
old answer event. Vectors and evidence are immutable until a transactional
pointer publication. Legacy consumers must not write to the same match docs.
"""

from __future__ import annotations

import hashlib
import time

import apache_beam as beam
from apache_beam.metrics import Metrics
from google.cloud import firestore

from ..common.definitions import COLLECTIONS
from ..utils import access_secret
from .answer_parsing import ParseAnswerStatementsDoFn
from .embedding import GenerateStatementEmbeddingsDoFn
from .proposal_versions import stamp_proposals
from .network_source import eligible_pair
from .live_refresh_store import RefreshStore, SupersededRefresh
from .match_percentage import CalculateAdjustedTopMatchPercentageDoFn
from .match_write_guard import build_match_write_fingerprint
from .next_question import (
    Layer1CandidateDoFn, Layer2CandidateDoFn, Layer3CandidateDoFn,
    Layer4CandidateDoFn, SelectBestQuestionDoFn,
)
from .reranking import CrossEncodeDoFn, RerankMatchesDoFn, read_pdf_from_firebase
from .live_refresh_vectors import RefreshVectors, NAMESPACE, vector_id
from .live_refresh_ranking import RefreshRanking, candidate_hit_is_current, summarize_evidence
from ..utils.question_helpers import answered_question_ids
from ..utils.matching_policy import parameters_for_claim
from ..utils.adaptive_batching import AdaptiveBatchSize


__all__ = ["LiveRefreshWorker", "NAMESPACE", "vector_id", "candidate_hit_is_current", "summarize_evidence",
           "model_outputs", "suggestion_fields"]


def model_outputs(stage, value, accepted_tag=None):
    """Do not interpret an error-tagged result as an empty successful result."""
    values, errors = [], 0
    for result in stage.process(value):
        if isinstance(result, beam.pvalue.TaggedOutput):
            if accepted_tag is not None and result.tag == accepted_tag:
                values.append(result.value)
            else:
                errors += 1
        elif accepted_tag is None:
            values.append(result)
    return values, errors


def suggestion_fields(user, selected):
    """Preserve the existing Firestore suggestion contract, including clearing."""
    candidate = selected.get("selected_question")
    layer = candidate.get("layer") if candidate else None
    states = {1: "layer1_ongoing", 2: "layer2_ongoing", 3: "layer3_ongoing", 4: "layer4_ongoing", 5: "layer5_ongoing"}
    if candidate and layer not in states:
        raise ValueError("Invalid selected question layer")
    return {
        "userId": user,
        "suggestionCompletionState": states[layer] if candidate else "no_candidates_found",
        "lastActivity": firestore.SERVER_TIMESTAMP,
        "nextSuggestionCandidateCount": selected.get("candidate_count", 0),
        "nextSuggestedQuestionId": candidate.get("id") if candidate else None,
        "nextSuggestedQuestionText": (candidate.get("text") or candidate.get("question_text")) if candidate else None,
        "nextSuggestedQuestionLayer": layer,
        "nextSuggestedQuestionSection": candidate.get("section") if candidate else None,
        "nextSuggestedQuestionTimestamp": firestore.SERVER_TIMESTAMP if candidate else None,
        "nextSuggestedQuestionReasoning": candidate.get("reasoning", "") if candidate else None,
        "nextSuggestionSource": (
            "reranking_top_match" if layer == 5 else
            candidate.get("candidate_source") or f"layer_{layer}" if candidate else None
        ),
        "nextSuggestedQuestionFramework": candidate.get("framework") if candidate else None,
        "nextSuggestedQuestionClarificationTag": candidate.get("clarificationTag") if candidate else None,
    }


class LiveRefreshWorker(RefreshVectors, RefreshRanking):
    """Synchronous orchestration inside a per-user, processing-time callback."""

    def __init__(self, args, db):
        self.args = args
        self.store = RefreshStore(db, args)
        self.db = db
        self.index = None
        self.stages_initialized = False
        self.last_cleanup = 0.0
        self.last_renewal = 0.0
        # Learn from real provider requests independently for each operation;
        # never exceed the previously established 50/100-item request caps.
        self.upsert_batching = AdaptiveBatchSize((10, 25, 50))
        self.fetch_batching = AdaptiveBatchSize((20, 50, 100))
        self.delete_batching = AdaptiveBatchSize((20, 50, 100))
        self.batch_size_metrics = {
            stage: Metrics.distribution("adaptive_refresh_live", stage + "_batch_size")
            for stage in ("upsert", "fetch", "delete")
        }
        self.batch_error_metrics = {
            stage: Metrics.counter("adaptive_refresh_live", stage + "_batch_errors")
            for stage in ("upsert", "fetch", "delete")
        }
        self.rerank_input_tokens = Metrics.distribution("adaptive_refresh_live", "rerank_input_tokens")
        self.rerank_output_tokens = Metrics.distribution("adaptive_refresh_live", "rerank_output_tokens")
        self.rerank_request_ms = Metrics.distribution("adaptive_refresh_live", "rerank_request_ms")
        self.rerank_missing_usage = Metrics.counter("adaptive_refresh_live", "rerank_missing_usage")
        self.optional_question_errors = Metrics.counter("adaptive_refresh_live", "question_stage_errors")
        self.statement_count = Metrics.distribution("adaptive_refresh_live", "statement_count")
        self.answer_cache_hits = Metrics.counter("adaptive_refresh_live", "answer_cache_hits")
        self.answer_cache_misses = Metrics.counter("adaptive_refresh_live", "answer_cache_misses")
        self.embedding_calls = Metrics.counter("adaptive_refresh_live", "statement_embedding_calls")
        self.answer_cache_fetch_errors = Metrics.counter("adaptive_refresh_live", "answer_cache_fetch_errors")
        self.queries = Metrics.counter("adaptive_refresh_live", "vector_queries")
        self.query_cache_hits = Metrics.counter("adaptive_refresh_live", "query_cache_hits")
        self.query_cache_misses = Metrics.counter("adaptive_refresh_live", "query_cache_misses")
        self.query_cache_read_errors = Metrics.counter("adaptive_refresh_live", "query_cache_read_errors")
        self.orphan_cleanup_errors = Metrics.counter("adaptive_refresh_live", "retired_vector_cleanup_errors")

    def observe_batch(self, stage, size, success):
        self.batch_size_metrics[stage].update(size)
        if not success:
            self.batch_error_metrics[stage].inc()

    def ensure_index(self):
        if self.index is None:
            from pinecone.grpc import PineconeGRPC
            self.index = PineconeGRPC(api_key=access_secret(self.args.project, "PINECONE_API_KEY")).Index(
                self.args.pinecone_index.lower().replace("_", "-")
            )

    def ensure_models(self):
        if self.stages_initialized:
            return
        self.ensure_index()
        args = self.args
        profiles = COLLECTIONS["USERS"]["USER_INFO"]
        summaries = COLLECTIONS["MARRIAGE_APP_SPECIFIC"]["PROFILE_SUMMARIES"]
        self.parser = ParseAnswerStatementsDoFn(args.project)
        self.embedder = GenerateStatementEmbeddingsDoFn(args.project)
        self.cross = CrossEncodeDoFn(args.project, profiles, summaries)
        self.reranker = RerankMatchesDoFn(
            args.project, profiles, args.pdf_bucket, args.pdf_instructions_path,
            model_name=args.adaptive_rerank_model,
        )
        self.layer1 = Layer1CandidateDoFn(args.project, args.region)
        self.layer2 = Layer2CandidateDoFn(args.project, profiles)
        self.layer3 = Layer3CandidateDoFn(args.project, args.region)
        self.layer4 = Layer4CandidateDoFn(args.project)
        self.selector = SelectBestQuestionDoFn(args.project, args.region)
        for stage in (self.parser, self.embedder, self.cross, self.reranker,
                      self.layer1, self.layer2, self.layer3, self.layer4, self.selector):
            stage.setup()
        if not self.parser.client or not self.embedder.client or not self.cross.cross_encoder_model or not self.reranker.openai_client or not self.reranker.ai_instructions:
            raise RuntimeError("Required adaptive matching model initialization failed")
        self.stages_initialized = True

    def heartbeat(self, claim, force=False):
        # Renew only within active work, using the same transactional source
        # fence. Long CPU/model work must not gain an unfenced extension.
        if force or time.monotonic() - self.last_renewal >= 45:
            self.store.renew(claim)
            self.last_renewal = time.monotonic()

    def retrieve(self, claim, rows, candidates):
        source = claim["source"]
        parameters = parameters_for_claim(claim, self.args)
        eligible = {
            user: candidate for user, candidate in candidates.items()
            if eligible_pair(source, candidate["source"])
        }
        return self.retrieve_eligible(claim, rows, eligible, parameters)

    def select_question(self, source, matches):
        user, questions = source["user"], source["questions"]
        candidates = {self.selector.HISTORY_TAG: [questions],
                      self.selector.reranking_results_tag: [{"matches": matches}]}
        errors = 0
        # Use the most recent tagged answer from the authoritative snapshot.
        tagged = [(qid, qa) for qid, qa in questions.items()
                  if isinstance(qa, dict) and qa.get("clarificationTag") == self.layer1.clarification_tag]
        if tagged:
            qid, qa = max(tagged, key=lambda x: str(x[1].get("updatedAt", "")))
            values, count = model_outputs(self.layer1, {
                "user_id": user, "question_id": qid, "clarificationTag": qa["clarificationTag"],
            }, self.layer1.OUTPUT_CANDIDATES_TAG)
            candidates[self.selector.LAYER1_TAG] = [row[1] for row in values]
            errors += count
        # Layer 2 can be evaluated from its loaded templates and the same snapshot.
        templates = self.layer2._layer2_templates
        if templates:
            answered = answered_question_ids(questions)
            candidates[self.selector.LAYER2_TAG] = [
                [template for qid, template in templates.items() if qid not in answered]
            ]
        else:
            errors += 1
        values, count = model_outputs(self.layer4, (user, questions), self.layer4.OUTPUT_CANDIDATES_TAG)
        candidates[self.selector.LAYER4_TAG] = [row[1] for row in values]
        errors += count
        if matches:
            values, count = model_outputs(self.layer3, {"user_id": user, "matches": matches}, self.layer3.OUTPUT_CANDIDATES_TAG)
            candidates[self.selector.LAYER3_TAG] = [row[1] for row in values]
            errors += count
        values, count = model_outputs(self.selector, (user, candidates))
        errors += count
        if errors:
            self.optional_question_errors.inc(errors)
        if not values or (errors and values[0].get("selected_question") is None):
            # Do not erase a valid suggestion because an optional model failed.
            return None
        return suggestion_fields(user, values[0])

    def refresh(self, claim):
        source, user = claim["source"], claim["user"]
        self.heartbeat(claim, force=True)
        # Revoking eligibility must not depend on model or index availability.
        # No new vectors are needed for a non-discoverable profile.
        if source["eligible"]:
            self.ensure_models()
            expected_instructions = claim.get("matching_policy", {}).get("instructions_sha256")
            if expected_instructions is not None and hashlib.sha256(self.reranker.ai_instructions.encode()).hexdigest() != expected_instructions:
                # A long-lived worker may have cached older instructions. Reload
                # before revoking; a provider read failure should simply retry.
                instructions = read_pdf_from_firebase(self.args.project, self.args.pdf_bucket,
                                                      self.args.pdf_instructions_path)
                self.reranker.ai_instructions = instructions
                if hashlib.sha256(instructions.encode()).hexdigest() != expected_instructions:
                    self.store.invalidate_matching_policy(claim)
                    raise SupersededRefresh("Ranking instructions do not match the validated policy")
        active, rows = self.current_vectors(claim)
        catalog_revision, candidates = self.store.candidate_snapshot(user, active["embeddingRecipe"], include_candidates=source["eligible"])
        self.heartbeat(claim)
        evidence, eligible = self.retrieve(claim, rows, candidates) if source["eligible"] else ({}, {})
        matches = self.rank(claim, evidence, eligible)
        self.heartbeat(claim)
        self.store.write_evidence(claim, evidence)
        enriched, errors = model_outputs(CalculateAdjustedTopMatchPercentageDoFn(), {
            "user_id": user, "matches": matches, "user_qas": source["questions"],
        })
        if errors or len(enriched) != 1:
            raise RuntimeError("Display score calculation failed")
        result = enriched[0]
        # Retain the existing match document contract; clear the old display
        # score on a valid empty candidate result.
        match_payload = {key: result[key] for key in (
            "matches", "topMatchPercentage", "rawTopMatchAiScore",
            "currentUserCoreProfileCompletenessFactor", "currentUserAnsweredCoreQuestionsCount",
            "totalCoreQuestionsInSystem", "minConfidenceWeightUsed",
        )}
        match_payload["matches"] = stamp_proposals(
            result["matches"], user, source["versions"],
            {key: value["source"]["versions"] for key, value in eligible.items()})
        match_payload["matchWriteFingerprint"] = build_match_write_fingerprint({**result, **match_payload})
        match_payload["matchWriteSourceVersion"] = source["versions"][0]
        match_payload["lastMatchWriteAt"] = firestore.SERVER_TIMESTAMP
        match_payload["last_updated"] = firestore.SERVER_TIMESTAMP
        suggestion = self.select_question(source, matches) if source["eligible"] else suggestion_fields(user, {})
        self.heartbeat(claim)
        expected = {
            candidate_id: {
                "versions": eligible[candidate_id]["source"]["versions"],
                "generation_id": eligible[candidate_id]["active"]["generationId"],
            }
            for candidate_id in evidence
        }
        changed = self.store.finish(claim, active, catalog_revision, expected, match_payload, suggestion)
        self.cleanup_retired_vectors()
        return {"user_id": user, "changed": changed, "matches": matches}
