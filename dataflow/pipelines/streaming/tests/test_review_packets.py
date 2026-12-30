"""Only fictional editorial decisions. No approvals are written to the catalogue."""
from contextlib import redirect_stderr
from datetime import date
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import patch

from ..evaluation import discovery, preference_review, relocation_review, review
from ..evaluation.preference import LABELS
from ..evaluation.ranking_form import render
from ..evaluation.knowledge import catalogue, LANGUAGES
from ..evaluation.review import compare, packet

TODAY = date(2026, 8, 1)


def completed(scope):
    sheet = packet(scope)
    sheet["reviewed_on"] = TODAY.isoformat()
    for item in sheet["items"].values():
        item["ratings"] = dict.fromkeys(item["ratings"], True)
    return sheet


def assess(*sheets):
    return compare(sheets[0]["scope"], (json.dumps(row) for row in sheets), today=TODAY)


class EditorialReviewTests(TestCase):
    def test_packets_include_each_proposal_both_prompts_and_provenance(self):
        for scope in LANGUAGES:
            sheet = packet(scope)
            self.assertEqual(len(sheet["items"]), 25)
            for entry in catalogue():
                item = sheet["items"][entry.id]
                self.assertEqual((item["digest"], item["url"]), (entry.digest, entry.url))
                self.assertEqual((item["question"], item["follow_up"]),
                                 (entry.question(scope), entry.question(scope, True)))
                self.assertEqual(set(item["ratings"].values()), {None})
            result = assess(completed(scope), completed(scope))
            self.assertFalse(result["delivery_authorized"])
            self.assertFalse(result["concerns"])
        self.assertTrue(all(entry.review == "proposed" for entry in catalogue()))

    def test_single_dissent_is_visible_and_never_averaged_away(self):
        a, b = completed("fr"), completed("fr")
        key = next(iter(a["items"]))
        for row in (a, b):
            row["items"][key]["ratings"]["follow_up"] = False
        b["items"][key]["ratings"]["safety"] = False
        result = assess(a, b)
        self.assertEqual(set(result["concerns"][key]), {"safety", "follow_up"})
        self.assertEqual(result["disagreements"], {key: ["safety"]})
        self.assertNotIn(a["copy"], json.dumps(result))

    def test_no_incomplete_stale_or_repeated_review(self):
        a = completed("sv")
        for sheets in [(a,), (a, a), (a, completed("fr")), (a, packet("sv"))]:
            with self.assertRaises(ValueError):
                assess(*sheets)
        for key, value in (("edition", True), ("reviewed_on", "2026-08-02"), ("reviewed_on", "2026-02-29"),
                           ("items", {}), ("extra", True)):
            with self.assertRaises(ValueError):
                assess(a, {**completed("sv"), key: value})
        for key in ("digest", "url", "question", "rationale", "scope", "sensitivity", "follow_up", "ratings"):
            b = completed("sv")
            next(iter(b["items"].values()))[key] = "changed"
            with self.assertRaises(ValueError):
                assess(a, b)
        b = completed("sv")
        next(iter(b["items"].values()))["ratings"]["safety"] = 1
        with self.assertRaises(ValueError):
            assess(a, b)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            compare("sv", ['{"copy":1,"copy":2}'])

    def test_blind_packets_bind_the_fictional_perspectives(self):
        a, b = completed("discovery"), completed("discovery")
        for item in a["items"].values():
            self.assertEqual(set(item), {"context", "question", "ratings"})
            item["ratings"]["safe"] = False
        result = assess(a, b)
        self.assertEqual(len(result["concerns"]), result["items"])
        self.assertFalse(result["delivery_authorized"])
        self.assertEqual(result["comparison"]["joint"]["culturally_useful_unanimous"], 1)
        scenes = (("Updated scene", "Updated reply"), *discovery.SCENES[1:])
        with patch.object(discovery, "SCENES", scenes), self.assertRaises(ValueError):
            assess(a, b)


class OfflineFormTests(TestCase):
    def assert_form(self, sheet, language):
        html = render(sheet)
        self.assertIn(f'lang="{language}" dir="{"rtl" if language == "ar" else "ltr"}"', html)
        self.assertIn("default-src 'none'", html)
        self.assertNotIn("<script src=", html)
        self.assertEqual(html.count("</script>"), 2)
        data = json.loads(html.split('id="data">', 1)[1].split('</script>', 1)[0])
        self.assertEqual(data["packet"], json.loads(json.dumps(sheet)))
        copy = data["copy"]
        for item in sheet["items"].values():
            for field, value in item["ratings"].items():
                self.assertTrue(copy[field].strip())
                self.assertEqual(value, [] if field == "evidence" else None)
        return copy

    def test_blank_forms_cover_each_localized_choice_and_criterion(self):
        for language in LANGUAGES:
            self.assert_form(packet(language), language)
            choices = self.assert_form(preference_review.packet(language), language)
            self.assertEqual(tuple(choices["decisions"]), (*LABELS, "unsure"))
            moves = self.assert_form(relocation_review.packet(language), language)
            self.assertEqual(tuple(moves["decisions"]), ("yes", "no", "ask"))
        self.assert_form(packet("discovery"), "en")

    def test_reference_and_quote_remain_inert(self):
        closing = "</script><script>window.unexpected = 1</script>"
        for sheet in (packet("sv"), preference_review.packet("sv")):
            item = next(iter(sheet["items"].values()))
            if "answers" in item:
                item["answers"][0]["text"] = closing
            else:
                item["url"] = closing
            self.assertNotIn(closing, render(sheet))
            self.assert_form(sheet, "sv")

    def test_html_option_only_issues_new_blank_copies(self):
        for tool in (review, preference_review, relocation_review):
            with patch("sys.argv", ["review", "sv", "returned.json", "--html"]), redirect_stderr(StringIO()) as err:
                with self.assertRaises(SystemExit):
                    tool.main()
            self.assertIn("only to issue a blank copy", err.getvalue())
