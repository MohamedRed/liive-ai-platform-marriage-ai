"""Unit-only sentinel values test rejection paths and arithmetic. No training or outcome dataset."""
from dataclasses import replace
from unittest import TestCase

from ..evaluation.research import Grant, Observation, Protocol, audit


def example():
    consent = "research-v1"
    design = Protocol(consent, 10, 20, 2, 1, (("A", 0.5), ("B", 0.5)), 0.1)
    rows = [
        Observation((str(i), str(i + 4)), (consent, consent), (f"r{i}", f"r{i + 4}"),
                    "verified-mutual-report",
                    "AB"[i % 2], t, t + 1, (("married", "ended")[i % 2],) * 2, 0.5, 0.25)
        for i, t in enumerate((2, 4, 10, 19))
    ]
    grants = {str(n): Grant(str(n), f"r{n}", consent, 1, 25, None) for n in range(8)}
    return design, rows, grants


class StudyChecks(TestCase):
    def setUp(self):
        self.design, self.rows, self.grants = example()

    def test_reports_only_aggregate_baseline_errors(self):
        result = audit(self.design, self.rows, self.grants, checked_at=21)
        self.assertEqual(set(result), {"development", "holdout"})
        for value in result.values():
            self.assertEqual(value, {"pairs": 2, "simple_brier": 0.25, "incumbent_brier": 0.3125})

    def test_rejects_withdrawal_and_inadequate_splits(self):
        for change in (dict(min_pairs_per_split=3), dict(min_per_outcome=2), dict(cutoff=3),
                       dict(reference_shares=(("A", 0.25), ("B", 0.75))), dict(allowed_deviation=float("nan")),
                       dict(consent_version="unified-network-v1"), dict(min_per_outcome=True)):
            with self.assertRaises(ValueError):
                audit(replace(self.design, **change), self.rows, self.grants, checked_at=21)
        del self.grants["5"]
        with self.assertRaises(ValueError):
            audit(self.design, self.rows, self.grants, checked_at=21)
        with self.assertRaises(ValueError):
            audit(self.design, [], {}, checked_at=21)

    def test_rejects_leakage_unobserved_outcomes_and_fabrication(self):
        for change in (dict(provenance="synthetic"), dict(provenance="fictional-spouse-simulation"),
                       dict(reports=("married", "unknown")), dict(reports=("inactive", "inactive")),
                       dict(consent_versions=("research-v1", "feedback-v1")), dict(stratum="A"),
                       dict(subjects=("3", "0")), dict(subjects=("3", "3")), dict(observed_at=21),
                       dict(predicted_at=9), dict(predicted_at=20), dict(simple_probability=True),
                       dict(incumbent_probability=float("nan")), dict(incumbent_probability=1.1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit(self.design, [*self.rows[:-1], replace(self.rows[-1], **change)], self.grants, checked_at=21)

    def test_receipts_must_be_continuous_through_the_actual_audit(self):
        for key in ("0", "4", "3", "7"):
            original = self.grants[key]
            for change in (
                dict(receipt="later-opt-in"), dict(version="feedback-v1"), dict(subject="someone-else"),
                dict(revoked_at=20), dict(revoked_at=21), dict(revoked_at=False), dict(expires_at=21),
                dict(granted_at=20), dict(granted_at=False), dict(expires_at=float("inf")),
            ):
                grants = {**self.grants, key: replace(original, **change)}
                with self.subTest(subject=key, change=change), self.assertRaises(ValueError):
                    audit(self.design, self.rows, grants, checked_at=21)
        with self.assertRaises(ValueError):
            audit(self.design, self.rows, {"0": "research-v1"}, checked_at=21)
        for when in (19, 25, True):
            with self.assertRaises(ValueError):
                audit(self.design, self.rows, self.grants, checked_at=when)

    def test_no_swapped_receipts_or_reuse_across_time_splits(self):
        for refs in (("r7", "r3"), ("r3", "r0"), ("r3",), ("r3", "r3")):
            changed = [*self.rows[:-1], replace(self.rows[-1], grant_receipts=refs)]
            with self.assertRaises(ValueError):
                audit(self.design, changed, self.grants, checked_at=21)
        self.grants["7"] = replace(self.grants["7"], receipt="r0")
        changed = [*self.rows[:-1], replace(self.rows[-1], grant_receipts=("r3", "r0"))]
        with self.assertRaises(ValueError):
            audit(self.design, changed, self.grants, checked_at=21)
