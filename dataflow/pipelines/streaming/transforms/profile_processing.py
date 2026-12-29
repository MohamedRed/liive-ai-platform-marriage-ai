"""Resolve a content-free trigger from the current verified network snapshot."""

import apache_beam as beam
from apache_beam.metrics import Metrics
from google.cloud import firestore

from .eligibility import looking_for_genders, profile_gender
from .network_source import current_member


def confirmed_input(source, question_id):
    if not source["eligible"]:
        return None
    row = source["questions"].get(question_id)
    if not isinstance(row, dict) or not all(
        isinstance(row.get(field), str) and row[field].strip() for field in ("question", "answer")
    ):
        return None
    # Downstream embedding needs only the validated search metadata. Never
    # propagate the private verification, location or full profile document.
    profile = source["profile"]
    return {
        "user_id": source["user"], "question_id": question_id,
        "profile_data": {"gender": profile_gender(profile), "lookingFor": looking_for_genders(profile)},
        "question_text": row["question"], "answer_text": row["answer"],
        "clarificationTag": row.get("clarificationTag"),
    }


class FetchProfileDoFn(beam.DoFn):
    OUTPUT_ERROR_TAG = "error"

    def __init__(self, project_id):
        self.project_id = project_id
        self.db = None
        self.rejected = Metrics.counter("FetchProfileDoFn", "expired_or_unavailable")

    def setup(self):
        try:
            self.db = firestore.Client(project=self.project_id)
        except Exception:
            self.db = None

    def process(self, event):
        if self.db is None:
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "FetchProfileDoFn setup failed"})
            return
        try:
            source = current_member(self.db, event["user_id"])
            record = confirmed_input(source, event["question_id"])
        except Exception:
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "Network snapshot failed"})
            return
        if record is None:
            self.rejected.inc()
            return
        yield record


@beam.ptransform_fn
def ProcessAndValidateProfile(pcoll, project_id):
    return (
        pcoll
        | "FetchVerifiedAnswer" >> beam.ParDo(FetchProfileDoFn(project_id))
          .with_outputs(FetchProfileDoFn.OUTPUT_ERROR_TAG, main="main")
    )
