"""Score only complete, current pairs using the same answers as adaptive ranking."""
import logging
import math
from typing import Any, Dict, List, Tuple

import apache_beam as beam
from apache_beam.metrics import Metrics
from google.cloud import firestore
from sentence_transformers import CrossEncoder

from .network_source import current_member, eligible_pair
from ..utils.profile_context import profile_text

CROSS_ENCODE_SUCCESS = 'CrossEncodeSuccess'
CROSS_ENCODE_ERRORS = 'CrossEncodeErrors'
PROFILE_FETCH_ERRORS_CROSS_ENCODE = 'ProfileFetchErrorsCrossEncode'

class CrossEncodeDoFn(beam.DoFn):
    """Reranks candidates using a Cross-Encoder model."""
    OUTPUT_ERROR_TAG = 'error'

    def __init__(self, project_id: str,
                 profiles_collection: str, # Main user profiles (e.g., USER_INFO)
                 profile_summaries_collection: str, # Dedicated summaries collection
                 model_name: str = 'cross-encoder/ms-marco-MiniLM-L-6-v2'):
        self.project_id = project_id
        self.profiles_collection = profiles_collection
        self.profile_summaries_collection = profile_summaries_collection # New arg
        self.model_name = model_name
        self.logger = logging.getLogger(__name__)
        self.db = None
        self.cross_encoder_model = None
        self.setup_error_message = None

        self.success_counter = Metrics.counter('CrossEncodeDoFn', CROSS_ENCODE_SUCCESS)
        self.error_counter = Metrics.counter('CrossEncodeDoFn', CROSS_ENCODE_ERRORS)
        self.profile_fetch_error_counter = Metrics.counter('CrossEncodeDoFn', PROFILE_FETCH_ERRORS_CROSS_ENCODE)

    def setup(self):
        self.logger.info(f"Setting up CrossEncodeDoFn. Initializing Firestore and loading cross-encoder model: {self.model_name}")
        try:
            self.db = firestore.Client(project=self.project_id)
            self.cross_encoder_model = CrossEncoder(self.model_name)
            self.setup_error_message = None
            self.logger.info("CrossEncodeDoFn setup complete.")
        except Exception as e:
            self.setup_error_message = f"CrossEncodeDoFn setup failed: {e}"
            self.logger.error(self.setup_error_message, exc_info=True)

    def process(self, element):
        if self.db is None or self.cross_encoder_model is None:
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "CrossEncodeDoFn setup failed"})
            return
        try:
            user, candidates = element
            source = current_member(self.db, user)
            text = profile_text(source) if source["eligible"] else ""
            pairs, results = [], []
            for row in candidates:
                if not text:
                    break
                candidate = current_member(self.db, row["matched_user_id"])
                if not eligible_pair(source, candidate):
                    continue
                other = profile_text(candidate)
                if not other:
                    self.profile_fetch_error_counter.inc()
                    yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "Missing candidate answers"})
                    continue
                pairs.append([text, other])
                results.append({**row, "participantVersions": source["versions"],
                                "candidateVersions": candidate["versions"]})
            if pairs:
                scores = self.cross_encoder_model.predict(pairs, show_progress_bar=False)
                if len(scores) != len(results) or not all(math.isfinite(score) for score in scores):
                    raise ValueError("Invalid cross-encoder response")
                for row, score in zip(results, scores):
                    row["cross_encoder_score"] = float(score)
                results.sort(key=lambda row: row["cross_encoder_score"], reverse=True)
            self.success_counter.inc()
            yield user, results
        except Exception:
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "Cross-encoding failed"})


@beam.ptransform_fn
def CrossEncodeCandidates(pcoll: beam.PCollection[Tuple[str, List[Dict[str, Any]]]],
                        project_id: str,
                        profiles_collection: str,
                        profile_summaries_collection: str, # Add new arg
                        model_name: str = 'cross-encoder/ms-marco-MiniLM-L-6-v2') -> beam.pvalue.DoOutputsTuple:
    """
    PTransform to rerank candidates using a Cross-Encoder model.

    Args:
        pcoll: PCollection of (triggering_user_id, list_of_top_candidate_dicts from scoreboard).
        project_id: GCP Project ID.
        profiles_collection: Firestore collection name for user profiles.
        profile_summaries_collection: Firestore collection for dedicated profile summaries.
        model_name: Name of the sentence-transformers CrossEncoder model.

    Returns:
        PCollectionTuple with:
         - 'main': (triggering_user_id, list_of_candidates_with_cross_encoder_scores)
         - 'error': PCollection of elements that failed processing.
    """
    return (
        pcoll
        | 'CrossEncodeCandidatePairs' >> beam.ParDo(
            CrossEncodeDoFn(
                project_id=project_id,
                profiles_collection=profiles_collection,
                profile_summaries_collection=profile_summaries_collection, # Pass to DoFn
                model_name=model_name
            )
          ).with_outputs(CrossEncodeDoFn.OUTPUT_ERROR_TAG, main='main')
    )
