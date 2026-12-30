"""No provider, outcome labels, specialist training or production configuration."""
from dataclasses import replace
from fractions import Fraction
import json
from unittest import TestCase

from ..evaluation.calibration import Assessment, assessments, compare, evaluate, run
from ..evaluation.cases import build_cases


class CalibrationTests(TestCase):
    def test_exact_ordinal_loss_compares_same_directions_using_only_development(self):
        dev = [Assessment(Fraction(0), 1, 0), Assessment(Fraction(1), 1, 2)]
        test = [Assessment(Fraction(1), 0.1, 1), Assessment(Fraction(0), 1, 0)]
        result = compare(dev, test)
        self.assertEqual(result["constant_rates"], (0.5, 0.5))
        self.assertEqual(result["development"]["overall"]["agreement_loss"], 0)
        self.assertEqual(result["holdout"]["overall"]["agreement_loss"], 0.25)
        self.assertEqual(result["holdout"]["overall"]["constant_loss"], 0.25)
        self.assertEqual(result["holdout"]["partial_evidence"]["agreement_loss"], 0.5)
        self.assertEqual(result["holdout"]["complete_evidence"]["agreement_loss"], 0)
        changed = compare(dev, [replace(row, grade=2) for row in test])
        self.assertEqual(changed["development"], result["development"])
        self.assertEqual(changed["holdout"]["levels"]["0"]["development_rates"], (0, 0))
        self.assertEqual(changed["holdout"]["levels"]["0"]["observed_rates"], (1, 1))

    def test_coverage_cannot_raise_or_lower_estimates(self):
        first = Assessment(Fraction(2, 4), 1, 2)
        second = Assessment(Fraction(1, 2), 0.2, 1)
        result = compare([first, second], [first, replace(first, coverage=0.1)])
        self.assertEqual(result["development"]["levels"]["1/2"]["directions"], 2)
        self.assertEqual(result["holdout"]["levels"]["1/2"]["development_rates"], (1, 0.5))
        complete, partial = (result["holdout"][name] for name in ("complete_evidence", "partial_evidence"))
        self.assertEqual(complete["agreement_loss"], partial["agreement_loss"])

    def test_unseen_levels_and_missing_evidence_are_distinct_abstentions(self):
        dev = [Assessment(Fraction(1), 1, 2)]
        test = [Assessment(None, 0, 0), Assessment(None, None, 1), Assessment(Fraction(1, 3), 1, 2)]
        result = compare(dev, test)["holdout"]
        self.assertEqual(result["no_preferences"], 1)
        self.assertEqual(result["overall"]["no_agreement_evidence"], 2)
        self.assertEqual(result["overall"]["unseen_agreement"], 1)
        self.assertEqual(result["overall"]["compared"], 0)
        self.assertIsNone(result["overall"]["constant_loss"])
        self.assertIsNone(result["overall"]["agreement_loss"])
        self.assertIsNone(result["levels"]["1/3"]["development_rates"])
        with self.assertRaises(ValueError):
            compare(test[:2], dev)
        with self.assertRaises(ValueError):
            compare(dev, [])

    def test_rejects_malformed_evidence_and_overlapping_people(self):
        for args in [(None, 1, 0), (Fraction(1), 0, 1), (Fraction(1), 1, True),
                     (Fraction(3, 2), 1, 2), (None, float("nan"), 1)]:
            with self.assertRaises(ValueError):
                Assessment(*args)
        cases = build_cases("development")
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            evaluate(cases, cases)

    def test_eligibility_first_and_no_ids_in_the_report(self):
        case = build_cases("development")[0]
        pool = tuple(replace(p, answers={"unreadable": None}) if p.uid in case.blocked else p for p in case.pool)
        self.assertEqual(len(list(assessments([replace(case, pool=pool)]))), 14)
        result = run()
        self.assertFalse(result["reviewed"] or result["promotion_allowed"])
        self.assertEqual(result["provider_requests"], 0)
        dumped = json.dumps(result, allow_nan=False)
        self.assertNotIn(case.source.uid, dumped)
        for split in ("development", "holdout"):
            report = result[split]
            full = report["overall"]
            self.assertEqual(full["directions"], 112)
            self.assertEqual(full["unseen_agreement"] + full["compared"] + full["no_agreement_evidence"], 112)
            self.assertEqual(report["partial_evidence"]["directions"] + report["complete_evidence"]["directions"]
                             + report["no_preferences"], 112)
        self.assertEqual(result["holdout"]["overall"]["unseen_agreement"], 16)
