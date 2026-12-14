"""Generation-isolated adaptive matching refresh for the initial pilot.

Each attempt consumes the authoritative Q&A snapshot, never the payload of an
old answer event. Vectors and evidence are immutable until a transactional
pointer publication. Legacy consumers must not write to the same match docs.
"""

from __future__ import annotations

import hashlib
import logging
import math
import time

import apache_beam as beam
from apache_beam.metrics import Metrics
from google.cloud import firestore

from ..common.definitions import COLLECTIONS
from ..utils import access_secret
from .answer_parsing import ParseAnswerStatementsDoFn
from .embedding import GenerateStatementEmbeddingsDoFn
from .eligibility import build_match_metadata, build_pinecone_hard_filter, is_candidate_hard_eligible
from .live_refresh_store import RefreshStore, SupersededRefresh, snapshot_data
from .match_percentage import CalculateAdjustedTopMatchPercentageDoFn
from .match_write_guard import build_match_write_fingerprint
from .next_question import (
    Layer1CandidateDoFn, Layer2CandidateDoFn, Layer3CandidateDoFn,
    Layer4CandidateDoFn, SelectBestQuestionDoFn,
)
from .reranking import CrossEncodeDoFn, RerankMatchesDoFn, read_pdf_from_firebase
from .scoring import calculate_weighted_match_score, calculate_candidate_compatibility_score
from ..utils.question_helpers import answered_question_ids
from ..utils.matching_policy import parameters_for_claim
from ..utils.model_inference import INFERENCE_FIELDS
from ..utils.adaptive_batching import AdaptiveBatchSize
from ..utils.incremental_refresh import (
    answer_fingerprint, embedding_recipe, previous_answer_entries,
    retrieval_context, query_vector_and_key, QUERY_CACHE_TTL_SECONDS,
)

logger = logging.getLogger(__name__)
NAMESPACE = "adaptive-marriage-v1"
MAX_STATEMENTS = 512
MAX_ANSWER_CACHE_ENTRIES = 2048
MAX_HITS_PER_CANDIDATE = 1000
MAX_TOTAL_HITS = 10000


def vector_id(user, generation, question_id, index):
    """Different attempts can never overwrite each other's vector IDs."""
    payload = "\0".join((user, generation, question_id, str(index)))
    return hashlib.sha256(payload.encode()).hexdigest()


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


def profile_text(source):
    # Do not reuse a profile summary or a truthfulness/lying inference from
    # an older answer generation. The model receives the exact Q&A snapshot.
    return "\n".join(
        "Q: " + str(qa.get("question") or qid) + "\nA: " + qa["answer"]
        for qid, qa in sorted(source["questions"].items())
        if isinstance(qa, dict) and isinstance(qa.get("answer"), str) and qa["answer"].strip()
    )


def chunks(items, size):
    for offset in range(0, len(items), size):
        yield items[offset:offset + size]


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


class LiveRefreshWorker:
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

    def build_vectors(self, claim, previous=None):
        source = claim["source"]
        # The cache manifest is published atomically with its vector generation.
        # Each new generation owns its IDs even if values came from an older one.
        claim["answer_cache"] = []
        if not source["eligible"]:
            self.store.register_vectors(claim, [])
            return []
        entries = previous_answer_entries(previous or {})
        work = []
        for question_id, qa in sorted(source["questions"].items()):
            if not isinstance(qa, dict):
                raise ValueError("Invalid answer record")
            answer = qa.get("answer")
            if answer is None or (isinstance(answer, str) and not answer.strip()):
                continue
            if not isinstance(answer, str):
                raise ValueError("Non-text answer record")
            question = qa.get("question") or question_id
            if not isinstance(question, str):
                raise ValueError("Non-text question record")
            if len(work) >= MAX_ANSWER_CACHE_ENTRIES:
                raise RuntimeError("Adaptive pilot answer-cache limit exceeded")
            fingerprint = answer_fingerprint(claim["user"], question_id, question, answer)
            cached = entries.get(question_id)
            if cached and cached["fingerprint"] != fingerprint:
                cached = None
            work.append((question_id, question, answer, fingerprint, cached))

        # Fetch only vectors for unchanged answers, in batches. A cache read
        # failure is a miss, never a reason to treat missing data as empty.
        reused = {}
        reuse_ids = [identifier for _, _, _, _, cached in work if cached
                     for identifier in cached["vectorIds"]]
        if reuse_ids:
            try:
                reused = {row[0]: row for row in self.load_vectors({
                    "generationId": previous["generationId"], "vectorIds": reuse_ids,
                })}
            except Exception:
                self.answer_cache_fetch_errors.inc()

        rows = []
        profile_metadata = build_match_metadata(source["profile"])
        for question_id, question, answer, fingerprint, cached in work:
            self.heartbeat(claim)
            prepared = []
            if cached is not None:
                for identifier in cached["vectorIds"]:
                    row = reused.get(identifier)
                    if row is None:
                        break
                    _, vector, metadata = row
                    if (metadata.get("user_id") != claim["user"]
                            or metadata.get("original_question_id") != question_id
                            or metadata.get("facet") not in ("attribute", "preference")):
                        break
                    prepared.append((metadata["facet"], vector))
                else:
                    # A valid empty parse is reusable too.
                    self.answer_cache_hits.inc()
                    cached = True
                if cached is not True:
                    cached = None
                    prepared = []
            if cached is None:
                self.answer_cache_misses.inc()
                statements = self.parser._get_statements_from_llm(question, answer)
                if not isinstance(statements, list):
                    raise RuntimeError("Answer parsing did not produce statements")
                if len(rows) + len(statements) > MAX_STATEMENTS:
                    raise RuntimeError("Adaptive pilot statement limit exceeded")
                for statement in statements:
                    self.heartbeat(claim)
                    facet = statement.get("facet")
                    text = statement.get("statement_text")
                    if facet not in ("attribute", "preference") or not isinstance(text, str) or not text.strip():
                        raise RuntimeError("Malformed parsed statement")
                    self.embedding_calls.inc()
                    embedding = self.embedder._get_embedding(f"Question: {question} [SEP] Statement: {text}")
                    if not embedding or any(not math.isfinite(x) for x in embedding):
                        raise RuntimeError("Invalid statement embedding")
                    prepared.append((facet, embedding))

            if len(rows) + len(prepared) > MAX_STATEMENTS:
                raise RuntimeError("Adaptive pilot statement limit exceeded")
            ids = []
            for index, (facet, embedding) in enumerate(prepared):
                identifier = vector_id(claim["user"], claim["attempt_id"], question_id, index)
                metadata = {
                    **profile_metadata,
                    "user_id": claim["user"], "original_question_id": question_id,
                    "facet": facet, "generation_id": claim["attempt_id"],
                }
                ids.append(identifier)
                rows.append((identifier, embedding, metadata))
            claim["answer_cache"].append({
                "questionId": question_id, "fingerprint": fingerprint, "vectorIds": ids,
            })

        self.statement_count.update(len(rows))
        # Persist the ID list before writing, even if a later batch fails.
        self.store.register_vectors(claim, [row[0] for row in rows])
        def upsert(batch):
            self.heartbeat(claim)
            return self.index.upsert(vectors=batch, namespace=NAMESPACE, timeout=30)
        for _ in self.upsert_batching.execute(rows, upsert, metrics=lambda size, ok: self.observe_batch("upsert", size, ok)):
            pass
        return rows

    def load_vectors(self, active):
        rows = []
        for identifiers, response in self.fetch_batching.execute(
            active.get("vectorIds", []), lambda batch: self.index.fetch(ids=batch, namespace=NAMESPACE),
            metrics=lambda size, ok: self.observe_batch("fetch", size, ok),
        ):
            found = response.vectors
            if set(found) != set(identifiers):
                raise RuntimeError("Vector generation not yet fully visible")
            for identifier in identifiers:
                vector = found[identifier]
                metadata = dict(vector.metadata or {})
                if metadata.get("generation_id") != active["generationId"]:
                    raise RuntimeError("Unexpected vector generation")
                values = list(vector.values)
                if not values or any(not math.isfinite(x) for x in values):
                    raise RuntimeError("Malformed stored vector")
                rows.append((identifier, values, metadata))
        return rows

    def current_vectors(self, claim):
        previous = snapshot_data(self.store.active_ref(claim["user"]).get())
        if (previous.get("sourceVersions") == claim["source"]["versions"]
                and previous.get("embeddingRecipe") == embedding_recipe()):
            return previous, self.load_vectors(previous)
        rows = self.build_vectors(claim, previous)
        ids = [row[0] for row in rows]
        # Verify visibility before making this generation eligible for retrieval.
        if ids:
            # Pinecone visibility is asynchronous. Bound retries before activation.
            for attempt in range(5):
                try:
                    self.load_vectors({"generationId": claim["attempt_id"], "vectorIds": ids})
                    break
                except RuntimeError:
                    if attempt == 4:
                        raise
                    time.sleep(2 ** attempt)
        active, _ = self.store.activate_vectors(claim, ids)
        if active["generationId"] != claim["attempt_id"]:
            rows = self.load_vectors(active)
        # Retired and abandoned IDs remain fenced out of queries immediately;
        # physical deletion is delayed and retried from the durable ledger.
        return active, rows

    def cleanup_retired_vectors(self):
        if time.monotonic() - self.last_cleanup < 60:
            return
        self.last_cleanup = time.monotonic()
        try:
            self.ensure_index()
            for doc in self.store.cleanup_candidates():
                ids = self.store.fence_cleanup(doc.id)
                if ids is None:
                    continue
                for _ in self.delete_batching.execute(
                    ids, lambda batch: self.index.delete(ids=batch, namespace=NAMESPACE, timeout=30),
                    metrics=lambda size, ok: self.observe_batch("delete", size, ok),
                ):
                    pass
                self.store.mark_cleaned(doc.id)
        except Exception:
            self.orphan_cleanup_errors.inc()

    def retrieve(self, claim, rows, candidates):
        source = claim["source"]
        parameters = parameters_for_claim(claim, self.args)
        eligible = {
            user: candidate for user, candidate in candidates.items()
            if is_candidate_hard_eligible(source["profile"], candidate["source"]["profile"],
                                          candidate["source"]["identity"], candidate["source"]["wali"])
        }
        generations = sorted(c["active"]["generationId"] for c in eligible.values())
        context = retrieval_context(
            eligible, index=self.args.pinecone_index, namespace=NAMESPACE,
            top_k=parameters["top_k"], preference_weight=parameters["preference_weight"],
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
        catalog_revision, candidates = self.store.candidate_snapshot(user)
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
        match_payload["matchWriteFingerprint"] = build_match_write_fingerprint(result)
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
