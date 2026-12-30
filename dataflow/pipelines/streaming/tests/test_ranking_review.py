"""Exercise review with fictional judgments. No reviewer identities or participant data."""
from copy import deepcopy
from dataclasses import replace
from datetime import date
import json
from unittest import TestCase

from ..evaluation.experiment import ARMS, measure
from ..evaluation.ranking_form import render
from ..evaluation.ranking_review import (
    DIRECTIONS, SCOPES, SPLITS, _pool, _pools, compare, packet,
)


def completed(scope):
    copy = packet(scope)
    copy["reviewed_on"] = "2026-10-10"
    for pool in _pools(scope).values():
        ratings = copy["items"][pool.code]["ratings"]
        for code, uid in pool.ids.items():
            ratings[code] = {**dict(zip(DIRECTIONS, pool.case.grades[uid])), "wording_clear": True}
    return copy


def assess(*sheets):
    return compare(sheets[0]["scope"], (json.dumps(row) for row in sheets), today=date(2026, 10, 10))


class RankingReviewTests(TestCase):
    def test_blind_packets_cover_the_full_current_eligible_interviews_in_all_eight_scopes(self):
        for scope in SCOPES:
            sheet = packet(scope)
            raw = json.dumps(sheet, indent=2, ensure_ascii=False).encode()
            self.assertLess(len(raw), 512_000)
            self.assertEqual(len(sheet["items"]), 2)
            pools = _pools(scope)
            for split, pool in pools.items():
                self.assertNotIn(split.encode(), raw)
                self.assertNotIn(pool.case.source.uid.encode(), raw)
                item = sheet["items"][pool.code]
                self.assertEqual(set(item), {"source", "candidates", "ratings"})
                self.assertEqual(len(item["source"]), 36)
                self.assertEqual(len(item["candidates"]), 7)
                self.assertEqual(set(item["ratings"]), set(item["candidates"]))
                for person in pool.case.pool:
                    self.assertNotIn(person.uid.encode(), raw)
                    included = [key for key, uid in pool.ids.items() if uid == person.uid]
                    if person.uid in pool.case.blocked:
                        self.assertFalse(included)
                        continue
                    code, = included
                    self.assertEqual(item["ratings"][code], dict.fromkeys((*DIRECTIONS, "wording_clear")))
                    self.assertEqual(item["candidates"][code], [
                        {"language": row.language, "question": row.question, "answer": row.answer}
                        for row in person.answers.values()
                    ])

    def test_script_closing_text_stays_inside_inert_json(self):
        sheet = packet("ar")
        injected = "</script><script>window.unexpected = 1</script>"
        next(iter(sheet["items"].values()))["source"][0]["answer"] = injected
        page = render(sheet)
        self.assertNotIn(injected, page)
        self.assertEqual(page.count("</script>"), 2)
        self.assertIn("default-src 'none'", page)
        self.assertIn('lang="ar" dir="rtl"', page)
        data = page.split('id="data">', 1)[1].split('</script>', 1)[0]
        self.assertEqual(json.loads(data)["packet"], sheet)

    def test_excluded_people_are_never_rendered_and_labels_do_not_order_candidates(self):
        pool = _pools("ar-mixed")["holdout"]
        case = pool.case
        peers = tuple(replace(p, answers={"unreadable": None}) if p.uid in case.blocked else p for p in case.pool)
        other = _pool(replace(case, pool=tuple(reversed(peers)), grades={}))
        self.assertEqual(other.item, pool.item)
        self.assertEqual(list(other.item["candidates"]), list(pool.item["candidates"]))
        self.assertEqual(other.code, pool.code)
        with self.assertRaisesRegex(ValueError, "Eligibility"):
            _pool(replace(case, blocked=()))

    def test_parallel_judgments_reproduce_each_arm_and_preserve_separate_directions(self):
        a, b = completed("fr-mixed"), completed("fr-mixed")
        result = assess(a, b)
        self.assertEqual(result["provider_requests"], 0)
        self.assertFalse(result["promotion_allowed"])
        dumped = json.dumps(result, allow_nan=False)
        self.assertNotIn(a["copy"], dumped)
        for split, pool in _pools("fr-mixed").items():
            stats = result[split]
            self.assertFalse(stats["unresolved"] or stats["differences_from_author"])
            self.assertEqual((stats["eligible"], stats["excluded"]), (7, 10))
            self.assertNotIn(pool.case.source.uid, dumped)
            self.assertEqual(result["calibration"][split]["overall"]["directions"], 14)
            for arm in ARMS:
                self.assertEqual(stats["scores"][arm], measure([pool.case], arm)[0]["metrics"])
            scores = stats["scores"]["one_way"]
            self.assertNotEqual(scores["forward"]["precision_at_k"], scores["reverse"]["precision_at_k"])

    def test_even_one_objection_blocks_the_entire_pool_and_cross_split_calibration(self):
        a, b, c = [completed("sv") for _ in range(3)]
        pool = _pools("sv")["development"]
        ratings = c["items"][pool.code]["ratings"]
        first, second, third = list(ratings)[:3]
        ratings[first]["forward"] = (ratings[first]["forward"] + 1) % 3
        ratings[second]["wording_clear"] = False
        for sheet in (a, b, c):
            sheet["items"][pool.code]["ratings"][third]["mutual"] = "unsure"
        result = assess(a, b, c)
        self.assertEqual(result["development"]["unresolved"],
                         {first: ["forward"], second: ["wording_clear"], third: ["mutual"]})
        self.assertIsNone(result["development"]["scores"])
        self.assertIsNone(result["calibration"])
        self.assertTrue(result["holdout"]["scores"])

    def test_alternate_unanimous_grades_replace_only_the_offline_reference(self):
        a, b = completed("ar"), completed("ar")
        pool = _pools("ar")["holdout"]
        for sheet in (a, b):
            for vote in sheet["items"][pool.code]["ratings"].values():
                vote["mutual"] = 0
        result = assess(a, b)["holdout"]
        self.assertTrue(result["differences_from_author"])
        for arm in ARMS:
            mutual = result["scores"][arm]["mutual"]
            self.assertIsNone(mutual["ndcg_at_k"])
            self.assertIsNone(mutual["recall_at_k"])
            self.assertEqual(mutual["ranking_hard_violations"], 0)
        self.assertEqual(_pools("ar")["holdout"].case.grades, pool.case.grades)

    def test_reuses_missing_rows_altered_text_and_invalid_grades_are_rejected(self):
        a, b = completed("en"), completed("en")
        for sheets in ((a,), (a, a), (a, packet("en")), (a, completed("en-mixed"))):
            with self.assertRaises(ValueError):
                assess(*sheets)
        for key, bad in (("forward", True), ("reverse", 1.0), ("mutual", 3), ("wording_clear", 1),
                         ("extra", True), ("mutual", None), ("reverse", "uncertain")):
            edited = deepcopy(b)
            item = next(iter(edited["items"].values()))
            next(iter(item["ratings"].values()))[key] = bad
            with self.assertRaises(ValueError):
                assess(a, edited)
        for field in ("ratings", "candidates", "source"):
            edited = deepcopy(b)
            next(iter(edited["items"].values()))[field].clear()
            with self.assertRaises(ValueError):
                assess(a, edited)
