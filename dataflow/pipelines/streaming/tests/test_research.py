"""Unit-only sentinel values test rejection paths and arithmetic. No training or outcome dataset."""
from dataclasses import replace
from unittest import TestCase

from ..evaluation.research import Observation, Protocol, audit


class StudyChecks(TestCase):
    def setUp(self):
        consent = "research-v1"
        self.design = Protocol(consent, 10, 20, 2, 1, (("A", 0.5), ("B", 0.5)), 0.1)
        self.rows = [
            Observation((str(i), str(i + 4)), (consent, consent), "verified-mutual-report",
                        "AB"[i % 2], t, t + 1, (("married", "ended")[i % 2],) * 2, 0.5, 0.25)
            for i, t in enumerate((2, 4, 10, 19))
        ]
        self.grants = {str(n): consent for n in range(8)}

    def test_reports_only_aggregate_baseline_errors(self):
        result = audit(self.design, self.rows, self.grants)
        self.assertEqual(set(result), {"development", "holdout"})
        for value in result.values():
            self.assertEqual(value, {"pairs": 2, "simple_brier": 0.25, "incumbent_brier": 0.3125})

    def test_rejects_withdrawal_and_inadequate_splits(self):
        for change in (dict(min_pairs_per_split=3), dict(min_per_outcome=2), dict(cutoff=3),
                       dict(reference_shares=(("A", 0.25), ("B", 0.75))), dict(allowed_deviation=float("nan")),
                       dict(consent_version="unified-network-v1"), dict(min_per_outcome=True)):
            with self.assertRaises(ValueError):
                audit(replace(self.design, **change), self.rows, self.grants)
        del self.grants["5"]
        with self.assertRaises(ValueError):
            audit(self.design, self.rows, self.grants)
        with self.assertRaises(ValueError):
            audit(self.design, [], {})

    def test_rejects_leakage_unobserved_outcomes_and_fabrication(self):
        for change in (dict(provenance="synthetic"), dict(provenance="fictional-spouse-simulation"),
                       dict(reports=("married", "unknown")), dict(reports=("inactive", "inactive")),
                       dict(consent_versions=("research-v1", "feedback-v1")), dict(stratum="A"),
                       dict(subjects=("3", "0")), dict(subjects=("3", "3")), dict(observed_at=21),
                       dict(predicted_at=9), dict(predicted_at=20), dict(simple_probability=True),
                       dict(incumbent_probability=float("nan")), dict(incumbent_probability=1.1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit(self.design, [*self.rows[:-1], replace(self.rows[-1], **change)], self.grants)
