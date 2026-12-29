import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from ..evaluation.discovery import exercise, report, review_sheet
from ..evaluation.knowledge import LANGUAGES, ROOT, Rehearsal, catalogue


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.entries = catalogue()
        self.approvals = {i.id: i.digest for i in self.entries}
        self.mock = [replace(i, review="approved") for i in self.entries]

    def test_no_published_questions(self):
        self.assertEqual(25, len(self.entries))
        self.assertEqual(25, len(self.approvals))
        for language in LANGUAGES:
            self.assertIsNone(Rehearsal(self.entries).next_prompt(
                language, self.approvals, opt_in=True, sensitive=True, private=True))

    def test_malformed_catalogue(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "catalogue"
            for filename, before, after in (
                    ("ar.csv", "L6_comfort", "L6_unknown"),
                    ("sv.csv", "L6_comfort", "L6_giving"),
                    ("sources.csv", "https:", "http:"),
                    ("insights.csv", "ordinary", "ambiguous"),
                    ("insights.csv", "mercy", "missing"),
                    ("fr.csv", "?", ".")):
                shutil.copytree(ROOT, root, dirs_exist_ok=True)
                file = root / filename
                file.write_text(file.read_text().replace(before, after, 1))
                with self.assertRaises(ValueError):
                    catalogue(root)

    def test_approval_binds_all_locales_and_sources(self):
        first = self.mock[0]
        modified = first.wording[:-1] + (("ar", "آخر؟", "لماذا؟"),)
        for fields in (dict(wording=modified), dict(scope="Different context"),
                       dict(review="rejected"), dict(sensitivity="private")):
            item = replace(first, **fields)
            self.assertIsNone(Rehearsal([item]).next_prompt(
                "en", self.approvals, opt_in=True, private=True))

    def test_skip_area_history_fatigue(self):
        session = Rehearsal(self.mock, history=["L6_comfort"], covered_areas=["plans"])
        def ask(lang, **choices):
            return session.next_prompt(lang, self.approvals, opt_in=True, **choices)
        self.assertEqual("L6_appreciation", ask("sv").id)
        self.assertEqual("L6_decisions", ask("ar", action="skip").id)
        self.assertIsNone(ask("en", tired=True))
        self.assertIsNone(ask("fr"))
        for value in (-1, True, 4):
            with self.assertRaises(ValueError):
                Rehearsal(self.mock, limit=value)
        with self.assertRaises(ValueError):
            ask_other = Rehearsal(self.mock)
            ask_other.next_prompt("de", self.approvals, opt_in=True)

    def test_one_optional_follow_up_with_current_permission(self):
        item = next(i for i in self.mock if i.id == "L6_location")
        for args in ({"private": True}, {"sensitive": 1}, {}):
            self.assertIsNone(Rehearsal([item]).next_prompt("en", self.approvals, opt_in=True, **args))
        for approvals, consent, sensitivity in (
                ({}, True, True), (self.approvals, False, True),
                (self.approvals, True, False), (self.approvals, True, True)):
            session = Rehearsal([item])
            first = session.next_prompt("sv", self.approvals, opt_in=True, sensitive=True)
            self.assertEqual(first.digest, item.digest)
            follow = session.next_prompt("fr", approvals, opt_in=consent, sensitive=sensitivity, action="follow_up")
            if approvals and consent and sensitivity:
                self.assertEqual(item.question("fr", True), follow.text)
            else:
                self.assertIsNone(follow)
            self.assertIsNone(session.next_prompt("ar", self.approvals, opt_in=True,
                                                  sensitive=True, action="follow_up"))

    def test_prompt_budget_includes_follow_up(self):
        session = Rehearsal(self.mock, limit=2)
        for action in ("next", "follow_up"):
            self.assertIsNotNone(session.next_prompt("ar", self.approvals, opt_in=True, action=action))
        self.assertIsNone(session.next_prompt("en", self.approvals, opt_in=True))


class DiscoveryTests(unittest.TestCase):
    def test_equal_budgets_and_unrated_results(self):
        arms = exercise()
        self.assertEqual(arms, exercise())
        for metrics in report(arms).values():
            self.assertEqual(metrics["nominations"], 12)
            self.assertIsNone(metrics["culturally_useful_unanimous"])
            self.assertEqual(0, metrics["provider_cost_eur"])
            self.assertEqual(12, sum(metrics["sensitivity"].values()))
        self.assertEqual(2, report(arms)["paired"]["repeated_within_scene"])

    def test_blind_review_requires_complete_sheets(self):
        arms = exercise()
        sheet = review_sheet(arms)
        for row in sheet.values():
            self.assertEqual(set(row), {"context", "question"})
        yes = dict.fromkeys(sheet, True)
        no = dict.fromkeys(sheet, False)
        for invalid in ([yes], [yes, {}], [yes, dict.fromkeys(sheet, 1)]):
            with self.assertRaises(ValueError):
                report(arms, reviews=invalid)
        self.assertEqual(0, report(arms, reviews=[yes, no])["paired"]["culturally_useful_unanimous"])
