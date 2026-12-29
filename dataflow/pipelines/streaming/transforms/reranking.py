# apps/marriage-ai/dataflow/pipelines/streaming/transforms/reranking.py
from __future__ import annotations

import apache_beam as beam
import logging
import io # For PDF reading
from typing import Dict, Any, Tuple, List

# Import third-party libraries used within DoFns
import openai
import PyPDF2
from google.cloud import firestore, storage
from apache_beam.metrics import Metrics
from .cross_encoding import CrossEncodeCandidates, CrossEncodeDoFn
from .compatibility_request import CompatibilityRequest
from .network_source import current_member, eligible_pair
from ..utils.profile_context import profile_text

# Import constants and metrics from common
from .common import MetricNames
from .match_write_guard import latest_source_version
# Import utility functions
from ..utils import access_secret
from ..utils.model_inference import DEFAULT_RERANK_MODEL

logger = logging.getLogger(__name__)

# --- Helper Functions --- #

def read_pdf_from_firebase(project_id: str, bucket_name: str, file_path: str) -> str:
    """Read PDF instructions from Firebase Storage (GCS)."""
    try:
        # Initialize GCS client - okay to do here as it's called infrequently during setup/process
        # Alternatively, pass client in if used very frequently
        storage_client = storage.Client(project=project_id)
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(file_path)

        logger.info(f"Downloading PDF from gs://{bucket_name}/{file_path}")
        pdf_content = blob.download_as_bytes()

        pdf_reader = PyPDF2.PdfReader(io.BytesIO(pdf_content))
        text = ""
        for page in pdf_reader.pages:
            extracted_text = page.extract_text()
            if extracted_text:
                 text += extracted_text + "\n"
        logger.info(f"Successfully extracted text from PDF: {len(text)} characters.")
        return text
    except Exception as e:
        logger.error(f"Failed to read PDF from Firebase Storage gs://{bucket_name}/{file_path}: {e}", exc_info=True)
        # Surface setup-time instruction load failures with the owning DoFn name
        # so DLQ rows identify the active reranking boundary.
        raise RuntimeError("RerankMatchesDoFn setup failed") from e


class RerankMatchesDoFn(CompatibilityRequest, beam.DoFn):
    OUTPUT_ERROR_TAG = 'error' # Define error tag
    # Uses OpenAI to rerank matches based on profile compatibility.
    # Expects scores to be provided in the input element.
    def __init__(self, project_id, profiles_collection, pdf_bucket, pdf_instructions_path, model_name=DEFAULT_RERANK_MODEL):
        self.model_name = model_name
        self.last_request_metrics = None
        self.project_id = project_id
        self.profiles_collection = profiles_collection # Firestore collection for profiles
        self.pdf_bucket = pdf_bucket
        self.pdf_instructions_path = pdf_instructions_path
        self.logger = logging.getLogger(__name__)
        self.error_counter = Metrics.counter('RerankMatchesDoFn', MetricNames.ERRORS)
        self.rerank_success_counter = Metrics.counter('RerankMatchesDoFn', 'rerank_success')
        self.fetch_profile_errors = Metrics.counter('RerankMatchesDoFn', 'fetch_profile_errors')
        self.openai_client = None
        self.db = None
        self.ai_instructions = None
        self.setup_error_message = None

    def setup(self):
        self.logger.info("Setting up RerankMatchesDoFn (OpenAI client, Firestore, PDF instructions)")
        try:
            self.db = firestore.Client(project=self.project_id)
            api_key = access_secret(self.project_id, "OPENAI_API_KEY")
            self.openai_client = openai.OpenAI(api_key=api_key)

            # Read ranking instructions during setup (reads once per worker)
            self.ai_instructions = read_pdf_from_firebase(
                project_id=self.project_id,
                bucket_name=self.pdf_bucket,
                file_path=self.pdf_instructions_path
            )
            self.setup_error_message = None
            self.logger.info("RerankMatchesDoFn setup complete.")

        except Exception as e:
            error_message = str(e)
            self.setup_error_message = (
                error_message
                if error_message.startswith("RerankMatchesDoFn setup failed")
                else f"RerankMatchesDoFn setup failed: {e}"
            )
            self.logger.error(self.setup_error_message, exc_info=True)

    def process(self, element):
        if not self.db or not self.openai_client or not self.ai_instructions:
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "RerankMatchesDoFn setup failed"})
            return
        try:
            user, data = element
            source = current_member(self.db, user)
            source_text = profile_text(source) if source["eligible"] else ""
            candidates = data["candidates"]
            version = latest_source_version(tuple(row.get("last_updated") for row in candidates))
            matches = []
            for row in candidates:
                if not source_text:
                    break
                candidate = current_member(self.db, row["matched_user_id"])
                if (row["participantVersions"] != source["versions"]
                        or row["candidateVersions"] != candidate["versions"]
                        or not eligible_pair(source, candidate)):
                    continue
                candidate_text = profile_text(candidate)
                if not candidate_text:
                    continue
                score, questions, error = self._get_compatibility_score_and_questions(
                    source_text, candidate_text, cross_encoder_score=row["cross_encoder_score"],
                    scoreboard_score=row["aggregated_score"],
                )
                if error:
                    yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "Compatibility unavailable"})
                    continue
                matches.append({
                    "id": candidate["user"], "scoreboard_score": row["aggregated_score"],
                    "cross_encoder_score": row["cross_encoder_score"], "ai_score": score,
                    "suggested_questions": [{"question": q["question"], "section": q["section"],
                                             "rationale": "Explore compatibility with a potential match."}
                                            for q in questions],
                    "sourceScoreboardUpdatedAt": row.get("last_updated"),
                    "candidateVersions": candidate["versions"],
                })
            matches.sort(key=lambda row: row["ai_score"], reverse=True)
            self.rerank_success_counter.inc(len(matches))
            yield {
                "user_id": user, "matches": matches, "participantVersions": source["versions"],
                "user_qas": source["questions"] if source["eligible"] else {},
                "sourceScoreboardMaxUpdatedAt": version, "matchWriteSourceVersion": version,
            }
        except Exception:
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "Ranking failed"})


@beam.ptransform_fn
def RerankAndScoreMatches(pcoll: beam.PCollection[Tuple[str, Dict[str, Any]]],
                          project_id: str,
                          profiles_collection: str,
                          pdf_bucket: str,
                          pdf_instructions_path: str) -> beam.pvalue.DoOutputsTuple:
    """Composite PTransform to rerank matches using an LLM.
       Input: PCollection of (triggering_user_id, data_dict)
              where data_dict = {'candidates': list_of_enriched_candidates, 'user_qas': user_qas_dict}
    """
    return (
        pcoll
        | "RerankWithLLM" >> beam.ParDo(RerankMatchesDoFn(
            project_id=project_id,
            profiles_collection=profiles_collection,
            pdf_bucket=pdf_bucket,
            pdf_instructions_path=pdf_instructions_path
        )).with_outputs(RerankMatchesDoFn.OUTPUT_ERROR_TAG, main='main')
    )
