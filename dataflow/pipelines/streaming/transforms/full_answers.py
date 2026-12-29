"""Key and load authoritative answers for legacy profile summarization."""
import logging
import traceback
from typing import Any, Dict, NamedTuple, Tuple

import apache_beam as beam
from apache_beam.metrics import Metrics
from google.cloud import firestore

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
        # Input element: (user_id, passthrough_data_dict)
        # passthrough_data_dict is the original element we want to enrich, e.g., output of ProcessAndValidateProfile
        # which is like {'user_id': ..., 'profile_data': actual_profile_from_user_info_coll, ...other_fields}
        user_id, passthrough_data = element

        if not self.db:
            error_message = self.setup_error_message or "FetchFullQAsDoFn setup failed"
            self.logger.error("FetchFullQAsDoFn: %s. Skipping Q&A fetch.", error_message)
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": error_message, "element": element})
            return

        if not user_id:
            self.logger.warning(f"FetchFullQAsDoFn: Missing user_id in input element: {element}")
            self.error_counter.inc()
            # Decide if this should go to error tag or just be dropped
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "Missing user_id in input", "element": element})
            return

        try:
            # self.logger.info(f"Fetching Q&As for user: {user_id} from {self.qa_collection_name}")
            qas_doc_ref = self.db.collection(self.qa_collection_name).document(user_id)
            qas_doc = qas_doc_ref.get()

            questions_answers_map = {}
            if qas_doc.exists:
                qas_data = qas_doc.to_dict()
                if qas_data and 'questions' in qas_data: # 'questions' is the map as per marriage.ts
                    questions_answers_map = qas_data['questions']
                    self.success_counter.inc()
                else:
                    self.logger.warning(f"Q&A document for user {user_id} exists but has no 'questions' field or is empty.")
                    self.not_found_counter.inc() # Or a different counter for malformed data
            else:
                self.logger.warning(f"No Q&A document found for user {user_id} in {self.qa_collection_name}. Summary will be based on empty Q&As.")
                self.not_found_counter.inc()

            # Enrich the passthrough_data. If it contains 'profile_data', add to it.
            # Otherwise, create a new structure.
            # The goal is that the output element for GenerateProfileSummaryDoFn is (user_id, dict_containing_qas)

            # The output of ProcessAndValidateProfile is a dict, not a tuple.
            # Let's assume the input to this DoFn will be the direct output of ProcessAndValidateProfile
            # which is: {'user_id': ..., 'profile_data': profile_from_user_info, ...other_fields}
            # So, `element` here should be that dict, and we should key it by user_id before this DoFn if it's not already.
            # For now, let's stick to the (user_id, passthrough_data) input assumption for this DoFn.

            # Construct the output. The PTransform wrapper will handle input keying.
            # We are creating a new dictionary that will be the second element of the output tuple.
            # It includes the original profile data and the fetched Q&As.
            output_profile_data_for_summary = passthrough_data.get('profile_data', {})
            output_profile_data_for_summary['questions_answers'] = questions_answers_map

            # Yield (user_id, enriched_profile_data_for_summary_input)
            # where enriched_profile_data_for_summary_input is what GenerateProfileSummaryDoFn expects as its second tuple element.
            yield (user_id, output_profile_data_for_summary)

        except Exception as e:
            self.logger.error(f"Error fetching Q&As for user {user_id}: {str(e)}\nTraceback: {traceback.format_exc()}", exc_info=True)
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "error_message": f"Failed to fetch Q&As for {user_id}: {str(e)}",
                "user_id": user_id,
                "original_passthrough_data": passthrough_data,
                "traceback": traceback.format_exc()
            })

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
