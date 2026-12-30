"""Exercise fictitious reviewers without approving a label or changing eligibility."""
from copy import deepcopy
from datetime import date
import json
from unittest import TestCase

from ..evaluation.relocation import ARMS, current, measure
from ..evaluation.relocation_cases import samples
from ..evaluation.relocation_review import QUESTIONS, SPLITS, compare, packet


def interviews(language, split):
    return [case for case in samples(split) if case.language == language]


def identify(sheet, case):
    answers = [{"number": str(i), "text": row.text} for i, row in enumerate(current(case.turns), 1)]
    code, = [code for code, item in sheet["items"].items() if item["answers"] == answers]
    return code


def completed(language):
    sheet = packet(language)
    sheet["reviewed_on"] = "2026-10-10"
    for split in SPLITS:
        for case in interviews(language, split):
            code = identify(sheet, case)
            evidence = [str(i) for i, row in enumerate(current(case.turns), 1) if row.key in case.evidence]
            sheet["items"][code]["ratings"] = {
                "decision": case.label, "evidence": evidence, "wording_clear": True,
            }
    return sheet


def assess(*sheets):
    return compare(sheets[0]["scope"], (json.dumps(row) for row in sheets), today=date(2026, 10, 10))


class RelocationReviewTests(TestCase):
    def test_blind_context_only_has_current_answers_and_no_model_or_author_labels(self):
        for language in QUESTIONS:
            sheet = packet(language)
            self.assertEqual(len(sheet["items"]), 8)
            self.assertEqual(set(sheet), {"schema", "edition", "scope", "copy", "reviewed_on", "items"})
            for split in SPLITS:
                for case in interviews(language, split):
                    code = identify(sheet, case)
                    item = sheet["items"][code]
                    self.assertRegex(code, r"^[a-f0-9]{16}$")
                    self.assertEqual(set(item), {"question", "answers", "ratings"})
                    self.assertEqual(item["question"], QUESTIONS[language])
                    self.assertEqual(item["ratings"], {"decision": None, "evidence": [], "wording_clear": None})
                    self.assertGreaterEqual(len(item["answers"]), 37)

    def test_two_matching_reviews_reproduce_author_counts_on_each_split(self):
        for language in QUESTIONS:
            a, b = completed(language), completed(language)
            result = assess(a, b)
            self.assertEqual(result["provider_calls"], 0)
            self.assertFalse(result["promotion_allowed"])
            self.assertNotIn(a["copy"], json.dumps(result))
            for split in SPLITS:
                report = result[split]
                self.assertEqual(report["cases"], 4)
                self.assertFalse(report["unresolved"] or report["differences_from_author"])
                for arm in ARMS:
                    expected, _ = measure(interviews(language, split), arm)
                    for key, value in report["scores"][arm].items():
                        self.assertEqual(value, expected[key])

    def test_any_dispute_or_wording_concern_withholds_the_whole_affected_split(self):
        a, b, c = (completed("fr") for _ in range(3))
        yes, no, _, _ = interviews("fr", "development")
        first, second = identify(c, yes), identify(c, no)
        c["items"][first]["ratings"].update(decision="ask", evidence=["1"])
        for sheet in (a, b, c):
            sheet["items"][second]["ratings"]["wording_clear"] = False
        result = assess(a, b, c)
        dev = result["development"]
        self.assertIsNone(dev["scores"])
        self.assertEqual(dev["unresolved"], {first: ["decision", "evidence"], second: ["wording_clear"]})
        self.assertEqual(dev["differences_from_author"], {first: ["decision", "evidence"]})
        self.assertTrue(result["holdout"]["scores"])

    def test_unanimous_alternative_grades_and_citations_drive_only_the_review_report(self):
        a, b = completed("en"), completed("en")
        yes = interviews("en", "development")[0]
        code = identify(a, yes)
        before = assess(a, b)["development"]["scores"]
        for sheet in (a, b):
            sheet["items"][code]["ratings"].update(decision="ask", evidence=["1", "2"])
        b["items"][code]["ratings"]["evidence"].reverse()
        result = assess(a, b)["development"]
        self.assertEqual(result["differences_from_author"], {code: ["decision", "evidence"]})
        after = result["scores"]
        self.assertEqual(after["all_current"]["false_willing"], before["all_current"]["false_willing"] + 1)
        self.assertEqual(after["claims_two"]["complete_contexts"], before["claims_two"]["complete_contexts"] - 1)
        self.assertEqual(interviews("en", "development")[0], yes)
        self.assertNotIn(current(yes.turns)[0].text, json.dumps(result))

    def test_incomplete_reused_changed_or_invalid_copies_are_rejected(self):
        a, b = completed("sv"), completed("sv")
        for sheets in ((a,), (a, a), (a, completed("fr")), (a, packet("sv")),
                       (a, {**b, "reviewed_on": "2026-10-11"})):
            with self.assertRaises(ValueError):
                assess(*sheets)
        for key, values in (("evidence", [[], "1", [1], ["0"], ["1", "1"], ["90"], [True], [{}]]),
                            ("decision", [None, "maybe", True]), ("wording_clear", [None, 1, "true"])):
            for value in values:
                changed = deepcopy(b)
                next(iter(changed["items"].values()))["ratings"][key] = value
                with self.assertRaises(ValueError):
                    assess(a, changed)
        next(iter(b["items"].values()))["answers"].reverse()
        with self.assertRaises(ValueError):
            assess(a, b)
