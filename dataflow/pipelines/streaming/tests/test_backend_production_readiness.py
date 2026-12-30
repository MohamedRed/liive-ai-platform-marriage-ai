"""Production-readiness regressions for the Marriage AI backend pipeline.

These tests intentionally avoid cloud dependencies. They verify that the active
backend modules can be imported and that previously observed wiring mistakes do
not regress. They run with stdlib unittest so the repo does not need pytest just
for static/backend contract checks.
"""

from __future__ import annotations

import unittest

from dataflow.pipelines.streaming.tests.readiness.packaging import PackagingChecks
from dataflow.pipelines.streaming.tests.readiness.streaming_inputs import StreamingInputsChecks
from dataflow.pipelines.streaming.tests.readiness.task_delivery import TaskDeliveryChecks
from dataflow.pipelines.streaming.tests.readiness.profile_history import ProfileHistoryChecks
from dataflow.pipelines.streaming.tests.readiness.deployment import DeploymentChecks
from dataflow.pipelines.streaming.tests.readiness.score_normalization import ScoreNormalizationChecks
from dataflow.pipelines.streaming.tests.readiness.callable_authorization import CallableAuthorizationChecks
from dataflow.pipelines.streaming.tests.readiness.match_eligibility import MatchEligibilityChecks
from dataflow.pipelines.streaming.tests.readiness.answer_extraction import AnswerExtractionChecks
from dataflow.pipelines.streaming.tests.readiness.final_selection import FinalSelectionChecks
from dataflow.pipelines.streaming.tests.readiness.write_guards import WriteGuardsChecks


class BackendProductionReadinessTests(
    PackagingChecks,
    StreamingInputsChecks,
    TaskDeliveryChecks,
    ProfileHistoryChecks,
    DeploymentChecks,
    ScoreNormalizationChecks,
    CallableAuthorizationChecks,
    MatchEligibilityChecks,
    AnswerExtractionChecks,
    FinalSelectionChecks,
    WriteGuardsChecks,
    unittest.TestCase,
):
    """Expose all backend contracts through the original test entry point."""


if __name__ == "__main__":
    unittest.main()
