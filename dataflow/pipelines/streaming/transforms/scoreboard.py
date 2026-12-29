# apps/marriage-ai/dataflow/pipelines/streaming/transforms/scoreboard.py
from __future__ import annotations

import apache_beam as beam
import logging
import traceback
from typing import Dict, Any, Iterable
from apache_beam.metrics import Metrics

from google.cloud import firestore
from google.cloud.firestore import SERVER_TIMESTAMP

from .scoring import (
    DEFAULT_WEIGHT_ATTRIBUTE_SIMILARITY,
    DEFAULT_WEIGHT_PREFERENCE_FULFILLMENT,
    calculate_candidate_compatibility_score,
    calculate_weighted_match_score,
    stable_match_evidence_id,
)

logger = logging.getLogger(__name__)

DEFAULT_SCOREBOARD_COLLECTION = "MATCH_CANDIDATE_SCOREBOARD"
SCOREBOARD_UPDATE_SUCCESS = 'ScoreboardUpdateSuccess'
SCOREBOARD_UPDATE_ERRORS = 'ScoreboardUpdateErrors'


class UpdateScoreboardDoFn(beam.DoFn):
    """Updates a Firestore scoreboard using idempotent match evidence documents.

    Earlier versions incremented candidate scores directly. That made Pub/Sub or
    Dataflow retries inflate compatibility scores because the same statement hit
    could be applied repeatedly. This writer stores each statement-level hit under
    a stable evidence id and recomputes the candidate total from evidence, so
    reprocessing the same hit overwrites evidence instead of double-counting it.
    """

    OUTPUT_ERROR_TAG = 'error'

    def __init__(self, project_id: str,
                 collection_name: str = DEFAULT_SCOREBOARD_COLLECTION,
                 weight_preference_fulfillment: float = DEFAULT_WEIGHT_PREFERENCE_FULFILLMENT,
                 weight_attribute_similarity: float = DEFAULT_WEIGHT_ATTRIBUTE_SIMILARITY):
        self.project_id = project_id
        self.collection_name = collection_name
        self.weight_preference_fulfillment = weight_preference_fulfillment
        self.weight_attribute_similarity = weight_attribute_similarity
        self.db = None
        self.logger = logging.getLogger(__name__)
        self.success_counter = Metrics.counter('UpdateScoreboardDoFn', SCOREBOARD_UPDATE_SUCCESS)
        self.error_counter = Metrics.counter('UpdateScoreboardDoFn', SCOREBOARD_UPDATE_ERRORS)
        self.weighted_score_sum = Metrics.counter(self.__class__.__name__, 'weighted_score_sum')
        self.evidence_count = Metrics.counter(self.__class__.__name__, 'scoreboard_evidence_written')
        self.setup_error_message = None

    def setup(self):
        try:
            self.db = firestore.Client(project=self.project_id)
            self.setup_error_message = None
            self.logger.info(f"UpdateScoreboardDoFn: Firestore client initialized for project {self.project_id}.")
        except Exception as e:
            self.setup_error_message = f"UpdateScoreboardDoFn setup failed: {e}"
            self.logger.error(self.setup_error_message, exc_info=True)

    def _candidate_doc_ref(self, triggering_user_id: str, matched_user_id: str):
        return (self.db.collection(self.collection_name)
                .document(triggering_user_id)
                .collection('candidate_scores')
                .document(matched_user_id))

    @staticmethod
    def _score_from_evidence_docs(evidence_docs: Iterable[Any], replacement_evidence_id: str, replacement_score: float) -> tuple[float, int]:
        """Recompute a candidate score from existing evidence plus replacement."""
        total_score = float(replacement_score)
        total_count = 1
        for doc in evidence_docs:
            if getattr(doc, 'id', None) == replacement_evidence_id:
                continue
            data = doc.to_dict() or {}
            score = data.get('weighted_score')
            try:
                total_score += float(score)
                total_count += 1
            except (TypeError, ValueError):
                continue
        return total_score, total_count

    def _write_scoreboard_evidence(self,
                                    triggering_user_id: str,
                                    matched_user_id: str,
                                    evidence_id: str,
                                    weighted_score: float,
                                    element: Dict[str, Any]) -> None:
        candidate_doc_ref = self._candidate_doc_ref(triggering_user_id, matched_user_id)
        evidence_ref = candidate_doc_ref.collection('evidence').document(evidence_id)
        evidence_collection_ref = candidate_doc_ref.collection('evidence')
        transaction = self.db.transaction()

        @firestore.transactional
        def update_in_transaction(transaction):
            existing_evidence_docs = list(evidence_collection_ref.stream(transaction=transaction))
            total_score, evidence_count = self._score_from_evidence_docs(
                existing_evidence_docs,
                evidence_id,
                weighted_score,
            )

            evidence_payload = {
                'weighted_score': float(weighted_score),
                'pinecone_score': element.get('pinecone_score'),
                'match_type': element.get('match_type'),
                'triggering_statement_id': element.get('triggering_statement_id'),
                'triggering_statement_facet': element.get('triggering_statement_facet'),
                'triggering_statement_text': element.get('triggering_statement_text'),
                'triggering_original_question_id': element.get('triggering_original_question_id'),
                'matched_statement_id': element.get('matched_statement_id'),
                'matched_statement_facet': element.get('matched_statement_facet'),
                'matched_statement_text': element.get('matched_statement_text'),
                'matched_original_question_id': element.get('matched_original_question_id'),
                'last_seen': SERVER_TIMESTAMP,
            }
            compatibility_score = calculate_candidate_compatibility_score(total_score, evidence_count)
            candidate_payload = {
                'score': compatibility_score,
                'compatibility_score': compatibility_score,
                'total_evidence_score': float(total_score),
                'evidence_count': evidence_count,
                'last_updated': SERVER_TIMESTAMP,
                'triggering_user_id': triggering_user_id,
                'matched_user_id': matched_user_id,
            }

            transaction.set(evidence_ref, evidence_payload, merge=True)
            transaction.set(candidate_doc_ref, candidate_payload, merge=True)

        update_in_transaction(transaction)

    def process(self, element: Dict[str, Any]):
        """
        Processes a match hit and updates the corresponding score in Firestore.
        Input element is expected to include triggering/matched user ids,
        triggering/matched statement ids, pinecone_score, and match_type.
        """
        if not self.db:
            error_message = self.setup_error_message or "UpdateScoreboardDoFn setup failed"
            self.logger.error("%s. Skipping update.", error_message)
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": error_message, "element": element})
            return

        try:
            triggering_user_id = element.get('triggering_user_id')
            matched_user_id = element.get('matched_user_id')
            pinecone_score = element.get('pinecone_score')
            match_type = element.get('match_type')
            evidence_id = stable_match_evidence_id(element)
            weighted_score = calculate_weighted_match_score(
                pinecone_score,
                match_type,
                self.weight_preference_fulfillment,
                self.weight_attribute_similarity,
            )

            if not triggering_user_id or not matched_user_id or not evidence_id or weighted_score is None:
                self.logger.warning(
                    "UpdateScoreboardDoFn: Missing/invalid required fields for scoreboard update. "
                    f"triggering_user_id={triggering_user_id}, matched_user_id={matched_user_id}, "
                    f"match_type={match_type}, pinecone_score={pinecone_score}, evidence_id={evidence_id}."
                )
                self.error_counter.inc()
                yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "Missing or invalid fields for scoreboard update", "element": element})
                return

            triggering_user_id = str(triggering_user_id)
            matched_user_id = str(matched_user_id)

            self._write_scoreboard_evidence(
                triggering_user_id=triggering_user_id,
                matched_user_id=matched_user_id,
                evidence_id=evidence_id,
                weighted_score=float(weighted_score),
                element=element,
            )

            self.success_counter.inc()
            self.evidence_count.inc()
            self.weighted_score_sum.inc(int(float(weighted_score) * 100))
            yield element

        except Exception as e:
            self.logger.error(f"UpdateScoreboardDoFn: Error updating Firestore for element {element}: {str(e)}\nTraceback: {traceback.format_exc()}", exc_info=True)
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "error_message": f"Firestore update failed: {str(e)}",
                "element": element,
                "traceback": traceback.format_exc()
            })


@beam.ptransform_fn
def WriteToScoreboard(pcoll: beam.PCollection[Dict[str, Any]],
                      project_id: str,
                      collection_name: str = DEFAULT_SCOREBOARD_COLLECTION,
                      weight_preference_fulfillment: float = DEFAULT_WEIGHT_PREFERENCE_FULFILLMENT,
                      weight_attribute_similarity: float = DEFAULT_WEIGHT_ATTRIBUTE_SIMILARITY
                      ) -> beam.pvalue.DoOutputsTuple:
    """Write statement-level match evidence and recomputed candidate scores."""
    return (
        pcoll
        | 'UpdateFirestoreScoreboard' >> beam.ParDo(
            UpdateScoreboardDoFn(
                project_id=project_id,
                collection_name=collection_name,
                weight_preference_fulfillment=weight_preference_fulfillment,
                weight_attribute_similarity=weight_attribute_similarity
            )
          ).with_outputs(UpdateScoreboardDoFn.OUTPUT_ERROR_TAG, main='main')
    )
