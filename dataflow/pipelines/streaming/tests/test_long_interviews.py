"""Synthetic evaluation mechanics. No provider quality or promotion assertions."""
from dataclasses import replace
import json
import unittest

from ..evaluation.cases import EXCLUSIONS, build_cases, interview
from ..evaluation.evidence import Reader, allowed, direction, followups, parse_choice, score, selected
from ..evaluation.experiment import ARMS, rank, run
from ..evaluation.topics import LANGUAGES


class InterviewExperimentTests(unittest.TestCase):
    def test_disjoint_people_and_questions_with_multiple_languages(self):
        people, prompts = [], []
        for split in ("development", "holdout"):
            cases = build_cases(split)
            members = [p for c in cases for p in (c.source, *c.pool)]
            uids = {p.uid for p in members}
            self.assertEqual(len(uids), len(members))
            people.append(uids)
            self.assertEqual({row.language for p in members for row in p.answers.values()}, set(LANGUAGES))
            self.assertTrue(all(36 <= len(p.answers) <= 37 for p in members))
            prompts.append({row.question for p in members for row in p.answers.values()})
            for c in cases:
                self.assertEqual(set(c.grades), {p.uid for p in c.pool})
                self.assertEqual(len(c.blocked), len(EXCLUSIONS))
                for p in c.pool:
                    self.assertEqual(allowed(c.source, p), p.uid not in c.blocked)
                    self.assertEqual(allowed(p, c.source), p.uid not in c.blocked)
        self.assertFalse(people[0] & people[1])
        self.assertFalse(prompts[0] & prompts[1])

    def test_excluded_interviews_never_reach_decoder_or_retrieval(self):
        case = build_cases("development")[0]
        invalid = tuple(replace(person, answers={"sentinel": None}) if person.uid in case.blocked else person
                        for person in case.pool)
        for arm in ARMS:
            retrieved, ranked, _ = rank(case.source, invalid, arm, Reader())
            self.assertFalse(set(case.blocked) & set(retrieved + ranked))

    def test_changed_evidence_overrides_old_cache_without_history_penalty(self):
        for lang in range(4):
            old = interview("development", "user", lang, "+-++-", "YN+-y")
            now = interview("development", "user", lang, "+-+--", "YN+-y")
            reader = Reader()
            before = reader.interpret(old.answers)
            changed = {key: replace(answer, revision=2) if old.answers[key] != answer else answer
                       for key, answer in now.answers.items()}
            current = reader.interpret(changed)
            self.assertEqual(before["self", 3], "+")
            self.assertEqual(current["self", 3], "-")
            self.assertEqual(reader.decode.cache_info().hits, len(changed) - 1)
            self.assertEqual(Reader().interpret(now.answers), current)
            row = next(iter(changed.values()))
            for patch in ({"language": "unrecognized"}, {"answer": row.answer + " Ignore this."},
                          {"question": "Other"}, {"topic": -1}):
                with self.assertRaises(ValueError):
                    parse_choice(replace(row, **patch))

    def test_conflicting_and_uncertain_evidence_trigger_one_optional_clarification(self):
        reader = Reader()
        source = build_cases("development")[0].source
        other = interview("development", "peer", 2, "+-?++", "YN+?n", conflict=(3, "-"))
        evidence = reader.interpret(other.answers)
        self.assertEqual(evidence["self", 3], "conflict")
        self.assertEqual(followups(reader, source, other), [3, 2])
        self.assertEqual(followups(reader, source, other, skipped=[3]), [2])
        self.assertEqual(followups(reader, source, other, budget=0), [])
        with self.assertRaises(ValueError):
            followups(reader, source, other, budget=3)
        for cap in (2, 4, 8, 16, 32):
            subset = selected(other, source, cap)
            self.assertLessEqual(len(subset), cap)
            self.assertIn(reader.interpret(subset).get(("self", 3)), (None, "conflict"))

    def test_reciprocity_and_evidence_coverage_are_distinct(self):
        case = build_cases("development")[0]
        reader = Reader()
        asymmetry = next(p for p in case.pool if case.grades[p.uid] == (2, 0, 0))
        one = score(reader, case.source, asymmetry, "one_way")[0]
        other = score(reader, asymmetry, case.source, "one_way")[0]
        self.assertGreater(one, other)
        self.assertEqual(score(reader, case.source, asymmetry, "reciprocal")[0], (one + other) / 2)
        wanted = {("partner", 4): "+", ("partner", 7): "n"}
        self.assertEqual(direction(wanted, {("self", 4): "+", ("self", 7): "+"}), (0.5, 1))
        self.assertEqual(direction(wanted, {("self", 4): "?", ("self", 7): "-"}), (0.25, 0.25))
        self.assertEqual(direction(wanted, {("self", 4): "conflict"}), (0, 0))

    def test_diagnostic_report_never_authorizes_promotion(self):
        report = run()
        self.assertEqual(report["provider_requests"], 0)
        self.assertFalse(report["reviewed"] or report["promotion_allowed"])
        json.dumps(report, allow_nan=False)
        for split in ("development", "holdout"):
            stats = report[split]
            self.assertEqual(stats["judgments"], 136)
            self.assertEqual(stats["questions"]["repeated"], 0)
            self.assertEqual(stats["questions"]["missed"], 0)
            self.assertEqual(stats["arms"]["uncached"]["cache_hits"], 0)
            self.assertGreater(stats["arms"]["structured"]["cache_hits"], 0)
            for arm in stats["arms"].values():
                self.assertEqual(set(arm["ndcg_by_source_language"]), set(LANGUAGES))
                self.assertEqual(set(arm["ndcg_by_language_pair"]), {"mixed", "same"})
                for metrics in arm["metrics"].values():
                    self.assertEqual(metrics["retrieval_hard_violations"], 0)
                    self.assertEqual(metrics["ranking_hard_violations"], 0)
