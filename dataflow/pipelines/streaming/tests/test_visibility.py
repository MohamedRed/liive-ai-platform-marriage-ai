"""Ranking and supervised contact must honor the same legacy privacy flags."""
import json
from pathlib import Path
from unittest import TestCase

from ..transforms.eligibility import is_profile_matchable, is_candidate_hard_eligible
from .test_network_source import preferences


class VisibilityTests(TestCase):
    def test_legacy_fields_never_override_restrictions(self):
        cases = Path(__file__).resolve().parents[4] / "functions-nodejs/src/__tests__/visibility-cases.json"
        for profile, expected in json.loads(cases.read_text()):
            with self.subTest(profile=profile):
                self.assertIs(is_profile_matchable(profile), expected)

    def test_block_integrity_and_case_sensitive_identifiers(self):
        valid = {"preferences": preferences(), "age": 25, "ageUpperBound": 26}
        a, b = dict(valid, id="AliceA"), dict(valid, id="BobB")
        proof = {"status": "verified"}
        self.assertTrue(is_candidate_hard_eligible(a, b, proof, proof))
        for value in (None, {}, 1, [False], [""], [" BobB "], ["BobB"], "other; BobB"):
            hidden = dict(a, privacy={"blockedUserIds": value})
            self.assertFalse(is_candidate_hard_eligible(hidden, b, proof, proof))
            self.assertFalse(is_candidate_hard_eligible(b, hidden, proof, proof))
        self.assertTrue(is_candidate_hard_eligible(dict(a, blockedUsers=["bobb"]), b, proof, proof))
