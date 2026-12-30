"""Exercise the CLI in clean Python processes without site packages or provider configuration."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest import TestCase
from unittest.mock import patch

from ..evaluation import discovery, experiment, report, report_summary
from ..evaluation.cases import SPLITS


def cli(seed, *flags):
    return subprocess.check_output(
        [sys.executable, "-S", "-m", "dataflow.pipelines.streaming.evaluation.report", *flags],
        env={"PYTHONHASHSEED": str(seed), "PYTHONUTF8": "1", "PATH": os.defpath},
        cwd=Path(__file__).resolve().parents[4],
    )


class OfflineReportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = cli(30)
        cls.result = json.loads(cls.raw)

    def test_repeatable_fictional_aggregates_only(self):
        self.assertEqual(self.raw, cli(874))
        self.assertEqual(self.result["provider_requests"], 0)
        self.assertEqual(self.result["provider_cost_eur"], 0)
        self.assertIs(self.result["independently_reviewed"], False)
        self.assertIs(self.result["promotion_allowed"], False)
        for key in ("elapsed_us", "uncached_us", "median_ms_per_pool", "local_timings", "userId",
                    "question", "answer", "profile", "sessionId", "reviewed_on"):
            self.assertNotIn(json.dumps(key).encode(), self.raw)
        for split in SPLITS:
            ranking = self.result["ranking"][split]
            self.assertEqual(len(ranking["arms"]), 11)
            self.assertEqual(ranking["case_count"], 8)
            self.assertEqual(ranking["judgments"], 136)
            self.assertEqual(self.result["calibration"][split]["overall"]["directions"], 112)
            self.assertEqual(len(self.result["relocation"][split]), 6)
            self.assertEqual(self.result["preferences"][split]["scoped"]["cases"], 40)
            self.assertNotEqual(self.result["fixture_sha256"]["development"]["preferences"],
                                self.result["fixture_sha256"]["holdout"]["preferences"])
        self.assertIsNone(self.result["discovery"]["joint"]["culturally_useful_unanimous"])

    def test_timings_remain_separate_and_summary_reproduces_the_same_metrics(self):
        timed = json.loads(cli(1, "--timings"))
        timing = timed.pop("local_timings")
        self.assertEqual(timed, self.result)
        for split in SPLITS:
            self.assertEqual(set(timing[split]["median_ms_per_pool"]), set(experiment.ARMS))
            self.assertGreaterEqual(timing[split]["relocation"]["claims_two"]["elapsed_us"], 0)
        summary = cli(23, "--markdown").decode()
        self.assertEqual(summary, report_summary.markdown(timed) + "\n")
        self.assertIn("Independent review is pending", summary)
        self.assertIn("Partner and context cues | Holdout | 18 of 24 | 1 | 1 | 2 |", summary)
        self.assertIn("Holdout, overall | 96 of 112 | 16 |", summary)
        self.assertIn("| One direction | 0.674 | 0.712 | 1.000 | 0.500 |", summary)

    def test_changes_to_fictional_context_change_the_relevant_fingerprint(self):
        before = self.result["fixture_sha256"]
        self.assertNotEqual(before["development"], before["holdout"])
        with patch.object(discovery, "SCENES", (("Different scenario", "Example"),)):
            after = report._fixtures()
        for split in SPLITS:
            self.assertEqual(before[split], after[split])
        self.assertNotEqual(before["discovery"], after["discovery"])

    def test_incomplete_or_unsafe_rankings_never_get_a_clean_summary(self):
        for direction in ("forward", "reverse", "mutual"):
            for stage in ("retrieval", "ranking"):
                for error in (1, None, False):
                    pool = deepcopy(self.result["ranking"]["holdout"])
                    pool["arms"]["structured"]["metrics"][direction][stage + "_hard_violations"] = error
                    with self.assertRaises(ValueError):
                        report._check_ranking(pool)
            pool = deepcopy(self.result["ranking"]["development"])
            del pool["arms"]["one_way"]["metrics"][direction]
            with self.assertRaises(ValueError):
                report._check_ranking(pool)
