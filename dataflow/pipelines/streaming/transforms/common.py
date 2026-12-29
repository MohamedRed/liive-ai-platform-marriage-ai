# apps/marriage-ai/dataflow/pipelines/streaming/transforms/common.py
import apache_beam as beam
import logging
import json
import traceback
from datetime import datetime, timezone
from apache_beam.metrics import Metrics
from apache_beam.io.filesystems import FileSystems
from ..common.definitions import COLLECTIONS # Ensure COLLECTIONS is available
from google.cloud import firestore
from typing import Dict, Any

# Configure logging (can be configured once in the main script)
# logger = logging.getLogger(__name__) # Each module can get its own logger if needed

class MetricNames:
    PROCESSED = 'processed_profiles'
    ERRORS = 'processing_errors'
    QUERIES = 'pinecone_queries'
    MISSING_USER_ID = 'missing_user_id'
    LLM_ERRORS = 'llm_errors'
    CANDIDATES_GENERATED = 'candidates_generated'

class DebugLogDoFn(beam.DoFn):
    """Record stage metadata without exposing private interview payloads."""

    def __init__(self, step_name):
        self.step_name = step_name
        self.logger = logging.getLogger(__name__)

    def process(self, element):
        self.logger.debug("%s: element type=%s", self.step_name, type(element).__name__)
        yield element


class ParseFirestoreTriggerEventDoFn(beam.DoFn):
    """Legacy consumers also treat a delivery as a wakeup only."""
    OUTPUT_ERROR_TAG = 'errors'

    def process(self, element):
        from .event_routing import route_message
        try:
            user, question = route_message(element)
            if question is None:
                raise ValueError("Expected a confirmed answer event")
        except (ValueError, AttributeError, TypeError, UnicodeError):
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error": "Invalid answer routing"})
            return
        yield {"user_id": user, "question_id": question}


class ExtractUserIDDoFn(beam.DoFn):
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        # Metrics counters should be initialized once per worker, Beam handles this.
        # It's okay to define them here.
        self.error_counter = Metrics.counter('ExtractUserIDDoFn', MetricNames.ERRORS)

    def process(self, element):
        # element can be PubsubMessage or dict (from test/other sources)
        try:
            # self.logger.info(f"Processing PubSub element: {element}") # Can be verbose
            user_id = None
            attributes = {}

            # Handle beam's PubsubMessage structure
            if hasattr(element, 'attributes') and isinstance(element.attributes, dict):
                attributes = element.attributes
                user_id = attributes.get('user_id')
            elif isinstance(element, dict):
                 # Dictionary format (e.g., from DLQ read or test)
                attributes = element.get('attributes', {}) # Get attributes dict if nested
                user_id = attributes.get('user_id')

                # Handle case where the element dict *is* the attributes
                if not user_id and 'user_id' in element:
                    user_id = element.get('user_id')
                    # In this case, the element itself might be what we want to log/pass to DLQ
                    attributes = element
            else:
                 self.logger.warning(f"Received unexpected element type for user ID extraction: {type(element)}")
                 # Decide what to do - skip, error, etc.
                 return

            if not user_id:
                self.logger.error("No user_id found in PubSub message attributes", extra={"attributes": attributes})
                # Let DLQ handle this - don't yield
                return

            # self.logger.info(f"Extracted user_id: {user_id}") # Can be verbose
            yield user_id

        except Exception as e:
            self.error_counter.inc()
            self.logger.error(f"Error extracting user_id: {str(e)}\nTraceback: {traceback.format_exc()}", exc_info=True)
            # Re-raising stops the element processing. The pipeline needs a DeadLetter sink.
            raise

class WriteToDLQFn(beam.DoFn):
    """Persist failure counts by processing stage without payloads or exceptions."""
    def __init__(self, output_path, stage):
        self.output_path = output_path
        self.stage = stage
        self.dlq_write_errors = Metrics.counter('WriteToDLQFn', 'dlq_write_errors')

    def process(self, failed_element_info):
        from uuid import uuid4
        record = {"stage": self.stage, "timestamp_utc": datetime.now(timezone.utc).isoformat()}
        try:
            filename = FileSystems.join(self.output_path.rstrip('/'), f"dlq-{uuid4().hex}.json")
            with FileSystems.create(filename) as output:
                output.write(json.dumps(record).encode("utf-8"))
        except Exception:
            self.dlq_write_errors.inc()
            raise RuntimeError("DLQ write failed") from None
        return []


class FetchUserHistoryDoFn(beam.DoFn):
    """Fetches the Q&A history (questions map) for a user from Firestore."""
    # Grouping tag, not a tagged output. The main output is implicit.
    HISTORY_TAG = 'user_history'
    ERROR_TAG = 'error'     # Tag for error output

    # Metrics constants
    FETCH_HISTORY_SUCCESS = 'FetchHistorySuccess'
    FETCH_HISTORY_ERRORS = 'FetchHistoryErrors'
    FETCH_HISTORY_NOT_FOUND = 'FetchHistoryNotFound' # User/QAs doc not found or no 'questions' field
    FETCH_HISTORY_MISSING_UID = 'FetchHistoryMissingUserId'

    def __init__(self, project_id: str, qa_collection_name: str):
        self.project_id = project_id
        self.qa_collection_name = qa_collection_name
        self.db = None
        self.setup_error_message = None
        self.logger = logging.getLogger(__name__)
        
        # Metrics
        self.success_counter = Metrics.counter(self.__class__.__name__, self.FETCH_HISTORY_SUCCESS)
        self.error_counter = Metrics.counter(self.__class__.__name__, self.FETCH_HISTORY_ERRORS)
        self.not_found_counter = Metrics.counter(self.__class__.__name__, self.FETCH_HISTORY_NOT_FOUND)
        self.missing_uid_counter = Metrics.counter(self.__class__.__name__, self.FETCH_HISTORY_MISSING_UID)

    def setup(self):
        try:
            self.db = firestore.Client(project=self.project_id)
            self.setup_error_message = None
            self.logger.info(f"{self.__class__.__name__}: Firestore client initialized for project {self.project_id}.")
        except Exception as e:
            self.setup_error_message = f"FetchUserHistoryDoFn setup failed: {str(e)}"
            self.logger.error(self.setup_error_message, exc_info=True)

    def process(self, element: Dict[str, Any]):
        # Expected input element: Dict from ParseFirestoreTriggerEventDoFn, e.g., {'user_id': ..., 'qa_id': ...}
        user_id = element.get('user_id')

        if not user_id:
            self.logger.warning(f"{self.__class__.__name__}: Missing user_id in input element: {element}")
            self.missing_uid_counter.inc()
            yield beam.pvalue.TaggedOutput(self.ERROR_TAG, {
                "error_message": "Missing user_id in input element",
                "element": element,
                "traceback": traceback.format_exc() # Will show where get was called on None if that's the case
            })
            return

        if not self.db:
            error_message = self.setup_error_message or "FetchUserHistoryDoFn setup failed"
            self.logger.error("%s. Cannot fetch history for %s.", error_message, user_id)
            self.error_counter.inc() # Counts as a processing error
            yield beam.pvalue.TaggedOutput(self.ERROR_TAG, {
                "error_message": error_message,
                "user_id": user_id,
                "element": element
            })
            return

        try:
            # self.logger.info(f"{self.__class__.__name__}: Fetching Q&A history for user: {user_id} from collection: {self.qa_collection_name}")
            qas_doc_ref = self.db.collection(self.qa_collection_name).document(user_id)
            qas_doc = qas_doc_ref.get()

            questions_answers_map = {}
            if qas_doc.exists:
                qas_data = qas_doc.to_dict()
                if qas_data and 'questions' in qas_data and isinstance(qas_data['questions'], dict):
                    questions_answers_map = qas_data['questions']
                    self.success_counter.inc()
                    # self.logger.info(f"{self.__class__.__name__}: Successfully fetched history for {user_id} with {len(questions_answers_map)} QAs.")
                else:
                    self.logger.warning(f"{self.__class__.__name__}: Q&A document for user {user_id} found, but 'questions' field is missing, empty, or not a dict.")
                    self.not_found_counter.inc() # History technically not found in expected format
                    # Yield empty map for this case, as user exists but history is malformed/empty
            else:
                self.logger.warning(f"{self.__class__.__name__}: No Q&A document found for user {user_id} in {self.qa_collection_name}. History will be empty.")
                self.not_found_counter.inc()
                # Yield empty map, user might be new or QAS doc not created yet

            # Yield to main output: (user_id, questions_answers_map)
            # This matches the expected structure for 'user_history_keyed' in streaming.py
            yield (user_id, questions_answers_map)

        except Exception as e:
            self.logger.error(f"{self.__class__.__name__}: Error fetching Q&A history for user {user_id}: {str(e)}", exc_info=True)
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.ERROR_TAG, {
                "error_message": f"Failed to fetch Q&A history for {user_id}: {str(e)}",
                "user_id": user_id,
                "element": element, # Original input element for context
                "traceback": traceback.format_exc()
            })
