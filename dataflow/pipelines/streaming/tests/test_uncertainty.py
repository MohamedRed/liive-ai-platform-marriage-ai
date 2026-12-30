"""Evidence masking on the offline ordinal benchmark."""

import json
from dataclasses import replace
from unittest import TestCase

from ..evaluation.cases import build_cases
from ..evaluation.uncertainty import masks, measure, observations, optional_preferences, run, support


class UncertaintyTests(TestCase):
    def test_only_soft_declared_preferences_supply_weights(self):
        claims = {("partner", i): value for i, value in enumerate(("Y", "N", "?", "+", "n", "conflict"))}
        claims["self", 9] = "-"
        self.assertEqual(optional_preferences(claims), {3: "+", 4: "n"})

    def test_agreement_does_not_increase_with_an_unrelated_answer(self):
        wanted = {0: "+", 1: "n", 2: "-"}
        actual = {("self", 0): "+", ("self", 1): "+", ("self", 2): "conflict"}
        one = support(wanted, actual, [0])
        self.assertEqual(one.agreement, 1)
        self.assertEqual(one.coverage, 3 / 7)
        self.assertEqual(one.bounds, (3 / 7, 1))
        self.assertEqual(one, support(wanted, {**actual, ("self", 3): "+"}, [0, 0, 3]))
        both = support(wanted, actual, wanted)
        self.assertEqual(both.agreement, 3 / 4)
        self.assertEqual(both.coverage, 4 / 7)
        self.assertEqual(both.bounds, (3 / 7, 6 / 7))
        for unknown in ("?", "conflict", None):
            none = support(wanted, {("self", 0): unknown}, [0])
            self.assertIsNone(none.agreement)
            self.assertEqual(none.coverage, 0)
            self.assertEqual(none.bounds, (0, 1))
        self.assertIsNone(support({}, {}, []).bounds)

    def test_skip_and_ties_before_revealing_answers(self):
        wanted = {1: "-", 2: "+", 3: "y"}
        self.assertEqual(masks(wanted, 1, True), [(1,), (2,)])
        self.assertEqual(masks(wanted, 2, False), [(1, 2), (1, 3), (2, 3)])
        self.assertEqual(masks(wanted, 2, True, [1]), [(2, 3)])
        self.assertEqual(masks(wanted, 1, True, wanted), [()])
        for invalid in (-1, 3, 0.1, True):
            with self.assertRaises(ValueError):
                masks(wanted, invalid, True)

    def test_one_direction_has_one_vote_and_abstention_has_no_grade(self):
        rows = [({1: "+"}, {("self", 1): "+"}, 0),
                ({1: "+", 2: "y"}, {("self", 1): "+", ("self", 2): "+"}, 2)]
        stats = measure(rows, 1)
        self.assertEqual(stats["opposite_extreme_share_when_scored"], .5)
        self.assertEqual(stats["mean_absolute_grade_gap_when_scored"], .5)
        blank = measure(rows, 0)
        self.assertEqual(blank["abstention_share"], 1)
        self.assertIsNone(blank["mean_absolute_grade_gap_when_scored"])

    def test_hard_exclusions_are_checked_before_reading_any_text(self):
        case = build_cases("development")[0]
        pool = tuple(replace(p, answers={"sentinel": None}) if p.uid in case.blocked else p for p in case.pool)
        self.assertEqual(len(list(observations([replace(case, pool=pool)]))), 14)
        with self.assertRaisesRegex(ValueError, "Eligibility"):
            list(observations([replace(case, blocked=())]))

    def test_report_contains_only_aggregate_diagnostics(self):
        report = run()
        self.assertFalse(report["promotion_allowed"] or report["reviewed"])
        self.assertEqual(report["provider_requests"], 0)
        payload = json.dumps(report, allow_nan=False)
        for split in ("development", "holdout"):
            self.assertNotIn(build_cases(split)[0].source.uid, payload)
            arms = report[split]
            for arm in arms.values():
                self.assertEqual(arm["directions"], 112)
            self.assertEqual(arms["all"]["mean_absolute_change_from_full_when_scored"], 0)
            self.assertLess(arms["all"]["mean_weight_resolved"], 1)
