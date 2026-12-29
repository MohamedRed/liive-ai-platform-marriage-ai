"""Key and load authoritative answers for legacy profile summarization."""
import logging
from typing import Any, Dict, NamedTuple, Tuple

import apache_beam as beam
from apache_beam.metrics import Metrics
from google.cloud import firestore
from .network_source import current_member

# --- Fetch Full Q&As for Summarization/Other Processing --- #
FETCH_FULL_QAS_SUCCESS = 'FetchFullQAsSuccess'
FETCH_FULL_QAS_ERRORS = 'FetchFullQAsErrors'
FETCH_FULL_QAS_NOT_FOUND = 'FetchFullQAsNotFound'


class FetchFullQAsResult(NamedTuple):
    main: Any
    error: Any


class KeyProfileForQAFetchDoFn(beam.DoFn):
    """Keys profile-processing outputs for full Q&A fetch."""

    OUTPUT_ERROR_TAG = 'error'

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.error_counter = Metrics.counter('KeyProfileForQAFetchDoFn', FETCH_FULL_QAS_ERRORS)

    def process(self, element: Dict[str, Any]):
        if not isinstance(element, dict):
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "error_message": "Invalid profile payload for Q&A fetch keying",
                "element": element,
            })
            return

        user_id = element.get('user_id')
        if not user_id:
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "error_message": "Missing user_id for Q&A fetch keying",
                "element": element,
            })
            return

        yield (user_id, element)


class FetchFullQAsDoFn(beam.DoFn):
    """Fetches the full Q&A document (questions_answers map) for a user from Firestore."""
    OUTPUT_ERROR_TAG = 'error'

    def __init__(self, project_id: str, qa_collection_name: str):
        self.project_id = project_id
        self.qa_collection_name = qa_collection_name # e.g., COLLECTIONS['MARRIAGE']['QAS']
        self.db = None
        self.logger = logging.getLogger(__name__)
        self.success_counter = Metrics.counter('FetchFullQAsDoFn', FETCH_FULL_QAS_SUCCESS)
        self.error_counter = Metrics.counter('FetchFullQAsDoFn', FETCH_FULL_QAS_ERRORS)
        self.not_found_counter = Metrics.counter('FetchFullQAsDoFn', FETCH_FULL_QAS_NOT_FOUND)
        self.setup_error_message = None

    def setup(self):
        try:
            self.db = firestore.Client(project=self.project_id)
            self.setup_error_message = None
            self.logger.info(f"FetchFullQAsDoFn: Firestore client initialized for project {self.project_id}.")
        except Exception as e:
            self.setup_error_message = f"FetchFullQAsDoFn setup failed: {str(e)}"
            self.logger.error(self.setup_error_message, exc_info=True)

    def process(self, element: Tuple[str, Dict[str, Any]]):
        user_id, _ = element
        if not user_id or not self.db:
            error_message = self.setup_error_message or "FetchFullQAsDoFn setup failed"
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": error_message})
            return
        try:
            source = current_member(self.db, user_id)
            if source["eligible"] and source["questions"]:
                self.success_counter.inc()
                yield user_id, {"questions_answers": source["questions"]}
        except Exception:
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "Summary snapshot failed"})


@beam.ptransform_fn
def FetchFullQAsForUser(pcoll: beam.PCollection[Dict[str,Any]],
                        project_id: str,
                        qa_collection_name: str) -> FetchFullQAsResult:
    """ PTransform to fetch the full Q&A document for a user.
        Input: PCollection of dictionaries (e.g., from ProcessAndValidateProfile) that contain a 'user_id'.
        Output: PCollectionTuple with 'main' as (user_id, enriched_profile_data_dict)
                where enriched_profile_data_dict contains the original 'profile_data'
                from the input element, now augmented with a 'questions_answers' map.
                And 'error' tag for errors.
    """
    keyed_results = (
        pcoll
        | 'KeyByUserForQAFetch' >> beam.ParDo(KeyProfileForQAFetchDoFn()).with_outputs(
            KeyProfileForQAFetchDoFn.OUTPUT_ERROR_TAG, main='main'
        )
    )
    fetch_results = (
        keyed_results['main']
        | 'FetchQADocument' >> beam.ParDo(
            FetchFullQAsDoFn(project_id=project_id, qa_collection_name=qa_collection_name)
          ).with_outputs(FetchFullQAsDoFn.OUTPUT_ERROR_TAG, main='main')
    )
    combined_errors = (
        (keyed_results[KeyProfileForQAFetchDoFn.OUTPUT_ERROR_TAG], fetch_results[FetchFullQAsDoFn.OUTPUT_ERROR_TAG])
        | 'FlattenFetchFullQAsErrors' >> beam.Flatten()
    )
    return FetchFullQAsResult(main=fetch_results['main'], error=combined_errors)
