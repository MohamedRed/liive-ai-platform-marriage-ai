from __future__ import annotations

import logging
from typing import Any, Dict

import apache_beam as beam
from apache_beam.metrics import Metrics
from google.cloud import firestore

from .scoreboard import DEFAULT_SCOREBOARD_COLLECTION
from .network_source import current_member, eligible_pair

DEFAULT_TOP_N_CANDIDATES = 10
FETCH_CANDIDATES_SUCCESS = 'FetchCandidatesSuccess'
FETCH_CANDIDATES_ERRORS = 'FetchCandidatesErrors'
NO_CANDIDATES_FOUND = 'NoCandidatesFound'


class FetchTopCandidatesDoFn(beam.DoFn):
    """Fetches top N candidates for a user from the Firestore scoreboard."""
    OUTPUT_ERROR_TAG = 'error'

    def __init__(self, project_id: str,
                 collection_name: str = DEFAULT_SCOREBOARD_COLLECTION,
                 top_n: int = DEFAULT_TOP_N_CANDIDATES):
        self.project_id = project_id
        self.collection_name = collection_name
        self.top_n = top_n
        self.db = None
        self.logger = logging.getLogger(__name__)
        self.success_counter = Metrics.counter('FetchTopCandidatesDoFn', FETCH_CANDIDATES_SUCCESS)
        self.error_counter = Metrics.counter('FetchTopCandidatesDoFn', FETCH_CANDIDATES_ERRORS)
        self.no_candidates_counter = Metrics.counter('FetchTopCandidatesDoFn', NO_CANDIDATES_FOUND)
        self.filtered_out_counter = Metrics.counter('FetchTopCandidatesDoFn', 'hard_filter_rejections')
        self.setup_error_message = None

    def setup(self):
        try:
            self.db = firestore.Client(project=self.project_id)
            self.setup_error_message = None
            self.logger.info("Scoreboard reader initialized")
        except Exception:
            self.setup_error_message = "FetchTopCandidatesDoFn setup failed"
            self.logger.error("FetchTopCandidatesDoFn setup failed")

    def process(self, triggering_user_id: str):
        """
        Processes a triggering_user_id and fetches their top candidates from the scoreboard.
        Input: triggering_user_id (str)
        Output: (triggering_user_id, list_of_top_candidates_details_dicts)
        """
        if not self.db:
            error_message = self.setup_error_message or "FetchTopCandidatesDoFn setup failed"
            self.logger.error("Scoreboard read unavailable")
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "error_message": error_message,
                "triggering_user_id": triggering_user_id
            })
            return

        try:
            source = current_member(self.db, triggering_user_id)
            if not source["profile"]:
                self.logger.error("Triggering profile unavailable for scoreboard lookup")
                self.error_counter.inc()
                yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                    "error_message": "Triggering profile unavailable for candidate fetch",
                    "triggering_user_id": triggering_user_id,
                    "operation": "fetch_triggering_profile",
                })
                return

            if not source["eligible"]:
                yield (triggering_user_id, [])
                return
            self.logger.info("Reading ranked candidates")
            candidate_scores_ref = self.db.collection(self.collection_name)\
                                          .document(triggering_user_id)\
                                          .collection('candidate_scores')

            query = candidate_scores_ref.order_by('score', direction=firestore.Query.DESCENDING)
            top_candidate_docs = query.stream()

            top_candidates_list = []
            for doc in top_candidate_docs:
                if doc.exists:
                    data = doc.to_dict()
                    if not eligible_pair(source, current_member(self.db, doc.id)):
                        self.filtered_out_counter.inc()
                        self.logger.info("Rejected an ineligible scoreboard candidate")
                        continue
                    top_candidates_list.append({
                        'matched_user_id': doc.id,
                        'aggregated_score': data.get('score'),
                        'evidence_count': data.get('evidence_count'),
                        'last_updated': data.get('last_updated')
                    })

                    if len(top_candidates_list) == self.top_n:
                        break

            if not top_candidates_list:
                self.logger.info("No ranked candidates available")
                self.no_candidates_counter.inc()
                yield (triggering_user_id, [])
                return

            self.success_counter.inc()
            yield (triggering_user_id, top_candidates_list)

        except Exception:
            self.logger.error("Scoreboard read failed")
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "error_message": "Firestore query failed for top candidates",
                "triggering_user_id": triggering_user_id,
            })


@beam.ptransform_fn
def FetchTopCandidatesFromScoreboard(pcoll: beam.PCollection[str],
                                     project_id: str,
                                     collection_name: str = DEFAULT_SCOREBOARD_COLLECTION,
                                     top_n: int = DEFAULT_TOP_N_CANDIDATES) -> beam.pvalue.DoOutputsTuple:
    """
    PTransform to fetch top N candidates for each user from the Firestore scoreboard.

    Returns a tuple where main output is (triggering_user_id,
    list_of_top_candidates_details_dicts), and error output contains failed
    triggering_user_id records.
    """
    return (
        pcoll
        | 'FetchTopNFromScoreboard' >> beam.ParDo(
            FetchTopCandidatesDoFn(project_id=project_id, collection_name=collection_name, top_n=top_n)
          ).with_outputs(FetchTopCandidatesDoFn.OUTPUT_ERROR_TAG, main='main')
    )
