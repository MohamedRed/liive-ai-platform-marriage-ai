"""Unreviewed preference exercises cannot set eligibility, rank, train or promote."""
from copy import deepcopy
from datetime import date
import json
from unittest import TestCase

from ..evaluation import preference, preference_review, report
from ..evaluation.cases import SPLITS
from ..evaluation.interview_turns import Turn, current
from ..evaluation.preference_cases import samples
from ..evaluation.topics import LANGUAGES


def scoped(*texts):
    turns = [Turn(str(i), 1, text) for i, text in enumerate(texts)]
    return preference.predict(turns, "scoped")


class PreferenceExperimentTests(TestCase):
    def test_disjoint_and_balanced_with_edits_and_mixed_conflicts(self):
        questions, keys = set(), set()
        for split in SPLITS:
            cases = list(samples(split))
            self.assertEqual(len(cases), 40)
            for lang in LANGUAGES:
                subset = [case for case in cases if case.language == lang]
                self.assertEqual({case.label for case in subset}, set(preference.LABELS))
                self.assertEqual(len(subset), 10)
                self.assertTrue(any(len(current(c.turns)) < len(c.turns) for c in subset))
                self.assertTrue(any(len(current(c.turns)) > 1 for c in subset))
            self.assertTrue(questions.isdisjoint(c.question for c in cases))
            questions.update(c.question for c in cases)
            for case in cases:
                self.assertTrue(keys.isdisjoint(t.key for t in case.turns))
                keys.update(t.key for t in case.turns)

    def test_attribute_quotes_conditions_and_negated_force_do_not_impose_requirements(self):
        for text in ("I must keep pets.", "« Mon conjoint doit avoir des chats. »",
                     "Min partner måste resa om vi flyttar.", "لا أشترط أن يسافر شريكي.",
                     "I don't require that my spouse travels.", "What would my partner prefer?",
                     "We adjusted to the new schedule."):
            self.assertEqual(scoped(text), "ask")
        self.assertEqual(scoped("I must keep pets.", "I prefer a spouse without pets."), "avoid")
        self.assertEqual(scoped("Min partner måste resa.", "My spouse must not travel."), "ask")
        self.assertEqual(scoped("My spouse must travel.", "Maybe my partner can travel."), "ask")

    def test_exploratory_scope_of_negation(self):
        for text, expected in (
            ("I prefer a spouse who never smokes.", "avoid"),
            ("Jag föredrar en partner som aldrig röker.", "avoid"),
            ("Je préfère un conjoint qui voyage, sans en faire une obligation.", "prefer"),
            ("أفضل أن يقرأ شريكي دون أن أفرض ذلك.", "prefer"),
            ("My partner must travel without demanding it.", "ask"),
            ("I prefer a partner who never goes without breakfast.", "ask"),
            ("Je préfère un conjoint sans voiture, sans l’exiger.", "avoid"),
        ):
            self.assertEqual(preference.predict([Turn("a", 1, text)], "negation"), expected)

    def test_answer_order_duplicate_delivery_newest_edit_and_conflicting_replay(self):
        old = Turn("x", 1, "My spouse must work nights.")
        new = Turn("x", 2, "I prefer a spouse without night shifts.")
        for arm in preference.ARMS:
            for seq in ((new, old), (old, new, old), (new, new)):
                self.assertEqual(preference.predict(seq, arm), "avoid")
            with self.assertRaises(ValueError):
                preference.predict([new, old, Turn("x", 1, "Another version.")], arm)
            with self.assertRaises(ValueError):
                preference.predict([Turn("x", True, new.text)], arm)

    def test_wrong_direction_unsupported_requirement_and_abstention_are_distinct(self):
        counts = preference.compare([
            ("exclude", "require"), ("important_against", "avoid"), ("unstated", "exclude"),
            ("ask", "prefer"), ("require", "ask"), ("prefer", "prefer"), ("ask", "ask"),
        ])
        self.assertEqual(counts, {
            "cases": 7, "clear": 4, "decisions": 5, "correct_decisions": 1,
            "polarity_errors": 1, "strength_errors_only": 1, "firm": 2, "correct_firm": 0,
            "missed_firm": 2, "false_firm": 2, "uncertain": 2, "resolved_uncertainty": 1,
            "unstated": 1, "misattributed": 1, "unnecessary_questions": 1, "questions": 2,
        })
        for rows in ([], [("ask", "unstated")], [("unsure", "require")]):
            with self.assertRaises(ValueError):
                preference.compare(rows)

    def test_report_splits_and_no_hidden_exclusions(self):
        data = preference.run()
        self.assertFalse(data["promotion_allowed"])
        self.assertFalse(data["reviewed"])
        self.assertEqual(data["provider_requests"], 0)
        for split in SPLITS:
            arms = data[split]
            report._check_preferences(arms, 40)
            for arm in arms.values():
                self.assertEqual(arm["clear"], 24)
                self.assertEqual(arm["firm"], 8)
                self.assertEqual(arm["questions"] + arm["decisions"], arm["cases"])
                self.assertEqual(arm["correct_decisions"] + arm["polarity_errors"] + arm["strength_errors_only"]
                                 + arm["misattributed"] + arm["resolved_uncertainty"], arm["decisions"])
            self.assertLess(arms["scoped"]["false_firm"], arms["keywords"]["false_firm"])
            with self.assertRaises(ValueError):
                report._check_preferences({"scoped": arms["scoped"]}, 40)
            arms["scoped"]["language"]["ar"]["false_firm"] += 1
            with self.assertRaises(ValueError):
                report._check_preferences(arms, 40)


def filled(lang):
    sheet = preference_review.packet(lang)
    sheet["reviewed_on"] = "2026-01-01"
    for item in sheet["items"].values():
        item["ratings"].update(decision="ask", wording_clear=True, evidence=["1"])
    return sheet


def compare(lang, *sheets):
    return preference_review.compare(lang, map(json.dumps, sheets), today=date(2026, 1, 2))


class PreferenceReviewTests(TestCase):
    def test_current_public_text_only_unique_copies_and_recalculation(self):
        for lang in LANGUAGES:
            sheet = preference_review.packet(lang)
            self.assertEqual(len(sheet["items"]), 20)
            for item in sheet["items"].values():
                self.assertEqual(set(item), {"question", "answers", "ratings"})
                self.assertEqual(item["ratings"], {"decision": None, "evidence": [], "wording_clear": None})
                for row in item["answers"]:
                    self.assertEqual(set(row), {"text", "number"})
            visible = [[r["text"] for r in i["answers"]] for i in sheet["items"].values()]
            expected = [[r.text for r in current(c.turns)] for s in SPLITS for c in samples(s) if c.language == lang]
            self.assertCountEqual(visible, expected)
            result = compare(lang, filled(lang), filled(lang))
            self.assertFalse(result["promotion_allowed"])
            for split in SPLITS:
                self.assertEqual(len(result[split]["consensus_changes"]), 8)
                self.assertEqual(result[split]["scores"]["scoped"]["uncertain"], 10)
                self.assertEqual(result[split]["scores"]["scoped"]["clear"], 0)

    def test_any_dispute_withholds_entire_affected_split(self):
        first, second = filled("en"), filled("en")
        code = next(code for code, item in second["items"].items() if len(item["answers"]) == 2)
        for changes in (dict(evidence=["2"]), dict(wording_clear=False), dict(decision="require"),
                        dict(decision="unsure")):
            updated = deepcopy(second)
            updated["items"][code]["ratings"].update(changes)
            result = compare("en", first, updated)
            self.assertEqual(sum(result[s]["scores"] is None for s in SPLITS), 1)
            self.assertTrue(any(code in result[s]["unresolved"] for s in SPLITS))
        for copy in (first, second):
            copy["items"][code]["ratings"]["decision"] = "unsure"
        result = compare("en", first, second)
        self.assertTrue(any(result[s]["scores"] is None for s in SPLITS))

    def test_no_reused_copy_mixed_language_changed_content_or_invalid_citations(self):
        first = filled("ar")
        for sheets in ((first,), (first, first), (first, filled("sv"))):
            with self.assertRaises(ValueError):
                compare("ar", *sheets)
        for changes in (dict(evidence=["1", "1"]), dict(evidence=["999"]), dict(evidence=[]),
                        dict(evidence=[True]), dict(decision="yes"), dict(wording_clear=1), None):
            second = filled("ar")
            item = next(iter(second["items"].values()))
            if changes:
                item["ratings"].update(changes)
            else:
                item["answers"][0]["text"] += "!"
            with self.assertRaises(ValueError):
                compare("ar", first, second)
