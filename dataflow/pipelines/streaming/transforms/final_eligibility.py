"""Final authoritative eligibility gate before match writes/actions.

Scoreboard fetch already applies hard eligibility before model reranking, but a
candidate can become ineligible after that point (deleted/hidden, verification
revoked, block list changed, etc.). This transform re-checks the database after
cross-encoder/LLM reranking and before final Firestore writes, delayed matching,
or notification/voice actions.
"""

from __future__ import annotations

import logging
import traceback
from typing import Any, Dict

import apache_beam as beam
from apache_beam.metrics import Metrics
from google.cloud import firestore

from .proposal_versions import stamp_proposals
from .network_source import current_member, eligible_pair

logger = logging.getLogger(__name__)


class FinalMatchEligibilityGateDoFn(beam.DoFn):
    """Filters reranked matches through the live authoritative hard gate."""

    OUTPUT_ERROR_TAG = "error"

    def __init__(self, project_id: str):
        self.project_id = project_id
        self.db = None
        self.logger = logging.getLogger(__name__)
        self.filtered_counter = Metrics.counter(self.__class__.__name__, "final_ineligible_matches_filtered")
        self.passed_counter = Metrics.counter(self.__class__.__name__, "final_eligible_matches_passed")
        self.error_counter = Metrics.counter(self.__class__.__name__, "final_eligibility_errors")
        self.setup_error_message = None

    def setup(self):
        try:
            self.db = firestore.Client(project=self.project_id)
            self.setup_error_message = None
            self.logger.info("FinalMatchEligibilityGateDoFn setup complete for project %s", self.project_id)
        except Exception as e:
            self.setup_error_message = f"FinalMatchEligibilityGateDoFn setup failed: {e}"
            self.logger.error(self.setup_error_message, exc_info=True)

    def process(self, element: Dict[str, Any]):
        if not self.db:
            error_message = self.setup_error_message or "FinalMatchEligibilityGateDoFn setup failed"
            self.logger.error("%s. Skipping.", error_message)
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "error_message": error_message,
                "element": element,
            })
            return

        if not isinstance(element, dict) or "user_id" not in element or "matches" not in element:
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "error_message": "Invalid element for final eligibility gate",
                "element": element,
            })
            return

        user_id = str(element.get("user_id"))
        matches = element.get("matches") or []
        if not isinstance(matches, list):
            self.error_counter.inc()
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "error_message": "matches must be a list for final eligibility gate",
                "element": element,
            })
            return

        try:
            source = current_member(self.db, user_id)
            if not source["profile"]:
                self.logger.error(
                    "FinalMatchEligibilityGateDoFn: triggering profile %s unavailable; cannot apply final hard gate.",
                    user_id,
                )
                self.error_counter.inc()
                yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                    "error_message": "Triggering profile unavailable for final eligibility gate",
                    "triggering_user_id": user_id,
                    "operation": "fetch_triggering_profile",
                    "matches": matches,
                    "element": element,
                })
                return

            if source["versions"] != element.get("participantVersions"):
                yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {"error_message": "Superseded ranking"})
                return
            filtered_matches = []
            candidate_versions = {}
            removed_count = 0
            for match in matches:
                if not isinstance(match, dict):
                    removed_count += 1
                    continue
                candidate = match.get('id')
                if not isinstance(candidate, str) or not candidate or "/" in candidate:
                    removed_count += 1
                    continue
                other = current_member(self.db, candidate)
                if other["versions"] == match.get("candidateVersions") and eligible_pair(source, other):
                    candidate_versions[candidate] = other["versions"]
                    filtered_matches.append({k: v for k, v in match.items() if k != "candidateVersions"})
                else:
                    removed_count += 1
                    self.logger.info(
                        "FinalMatchEligibilityGateDoFn: filtered ineligible final match %s for user %s.",
                        match.get('id'),
                        user_id,
                    )

            if removed_count:
                self.filtered_counter.inc(removed_count)
            if filtered_matches:
                self.passed_counter.inc(len(filtered_matches))
            filtered_matches = stamp_proposals(filtered_matches, user_id, source["versions"], candidate_versions)
            yield {**element, "matches": filtered_matches, "candidateVersions": candidate_versions}

        except Exception as e:
            self.error_counter.inc()
            self.logger.error(
                "FinalMatchEligibilityGateDoFn failed for user %s: %s\nTraceback: %s",
                user_id,
                e,
                traceback.format_exc(),
                exc_info=True,
            )
            yield beam.pvalue.TaggedOutput(self.OUTPUT_ERROR_TAG, {
                "error_message": f"Final eligibility gate failed: {str(e)}",
                "element": element,
                "traceback": traceback.format_exc(),
            })


@beam.ptransform_fn
def ApplyFinalMatchEligibilityGate(pcoll: beam.PCollection[Dict[str, Any]], project_id: str) -> beam.PCollectionTuple:
    """Re-check hard eligibility after LLM reranking and before side effects."""
    return (
        pcoll
        | "FilterFinalMatchesByEligibility" >> beam.ParDo(
            FinalMatchEligibilityGateDoFn(project_id=project_id)
        ).with_outputs(FinalMatchEligibilityGateDoFn.OUTPUT_ERROR_TAG, main="main")
    )
