"""Free-text scores are diagnostics. These tests use no matching service or provider."""
from collections import Counter
from dataclasses import replace
from unittest import TestCase

from ..evaluation.relocation import ARMS, current, measure, predict, run
from ..evaluation.relocation_cases import Turn, samples


class RelocationTests(TestCase):
    def test_authored_splits_and_evidence_keys(self):
        statements = set()
        for split in ("development", "holdout"):
            cases = list(samples(split))
            self.assertEqual(Counter(case.language for case in cases), dict.fromkeys(("en", "ar", "fr", "sv"), 4))
            self.assertEqual(Counter(case.label for case in cases), {"yes": 4, "no": 4, "ask": 8})
            for case in cases:
                rows = current(case.turns)
                self.assertGreaterEqual(len(rows), 37)
                self.assertTrue(case.evidence.issubset({row.key for row in rows}))
                for row in rows:
                    if row.key in case.evidence:
                        self.assertNotIn(row.text, statements)
                        statements.add(row.text)

    def test_late_delivery_does_not_restore_overwritten_text(self):
        old = Turn("one", 1, "I can move.")
        new = Turn("one", 2, "Jag kan inte flytta.")
        for turns in ((old, new), (new, old), (old, new, old, new)):
            for arm in ARMS:
                decision, rows = predict(turns, arm)
                self.assertEqual(rows, (new,))
                if arm != "mention":
                    self.assertEqual(decision, "no")
        for invalid in (replace(old, text="Different"), replace(old, revision=True), replace(old, revision=0)):
            with self.assertRaises(ValueError):
                predict([old, invalid], "recent_eight")

    def test_negation_condition_quotation_and_conflicting_current_answers(self):
        for text, expected in (
            ("I can move if we get a home.", "ask"),
            ("She said “I can move”.", "ask"),
            ("Jag vill inte flytta till Stockholm.", "no"),
            ("Je peux déménager.", "yes"),
            ("لا أستطيع الانتقال إلى ستوكهولم.", "no"),
            ("My partner can move to Stockholm.", "ask"),
            ("I can move. I cannot relocate.", "ask"),
            ("I can move. Jag kan inte flytta.", "ask"),
        ):
            self.assertEqual(predict([Turn("a", 1, text)], "all_current")[0], expected)
        turns = [Turn("a", 1, "I can move to Stockholm."), Turn("b", 1, "Je ne peux pas déménager.")]
        self.assertEqual(predict(turns, "topic_one")[0], "yes")
        self.assertEqual(predict(turns, "claims_two")[0], "ask")

    def test_metrics_distinguish_abstaining_from_retaining_evidence(self):
        example = next(samples("holdout"))
        missing = replace(example, label="ask", turns=example.turns + tuple(
            Turn(str(i), 1, "I read at the library.") for i in range(8)))
        result, answers = measure([missing], "recent_eight")
        self.assertEqual(answers, ("ask",))
        self.assertEqual(result["clarifications_on_ambiguous"], 1)
        self.assertEqual(result["informed_clarifications"], 0)

    def test_cache_parity_budgets_and_non_promotion(self):
        result = run()
        self.assertEqual(result["provider_calls"], 0)
        self.assertFalse(result["promotion_allowed"])
        for split in ("development", "holdout"):
            rows = result[split]
            self.assertEqual(rows["all_current"]["complete_contexts"], 16)
            self.assertEqual(rows["mention"]["false_willing"], 12)
            self.assertLess(rows["claims_two"]["selected_bytes"], rows["all_current"]["selected_bytes"])
            self.assertGreater(rows["topic_one"]["false_willing"], 0)
            for name in ARMS:
                values = rows[name]
                self.assertEqual(values["answered"] + values["questions"], values["cases"])
                self.assertGreater(values["cache_hits"], 0)
                for case in samples(split):
                    _, selected = predict(case.turns, name)
                    budget = ARMS[name][1]
                    if budget:
                        self.assertLessEqual(len(selected), budget)
        self.assertLess(result["holdout"]["all_current"]["correct_decisions"], 8)
