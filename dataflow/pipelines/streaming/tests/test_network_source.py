"""Credential-free examples of shared-network enrollment and revocation."""

import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from ..transforms.eligibility import build_match_metadata, is_candidate_hard_eligible
from ..transforms.network_source import CONSENT_VERSION, read_network_source


def snapshot(key, data):
    return SimpleNamespace(id=key, exists=data is not None, to_dict=lambda: data,
                           update_time=datetime(2026, 1, 1, tzinfo=timezone.utc))


def identity(field, key):
    session = "vs_" + key
    return {field: key, "status": "verified", "sessionId": session, "provider": "stripe",
            "environment": "sandbox", "policy": "stripe-document-v1",
            "ageProof": {"years": 27, "sessionId": session, "checkedAt": datetime.now(timezone.utc)}}


class NetworkSourceTests(TestCase):
    def setUp(self):
        env = patch.dict(os.environ, JM_IDENTITY_ENVIRONMENT="sandbox")
        env.start()
        self.addCleanup(env.stop)
        self.db = MagicMock()
        self.tx = object()
        self.profile = {"userId": "a", "age": 27, "gender": "male", "lookingFor": ["female"],
                        "matching": {"enabled": True, "consentVersion": CONSENT_VERSION}}
        self.docs = {
            ("QAS", "a"): {"questions": {}},
            ("USER_INFO", "a"): self.profile,
            ("ID_VERIFICATIONS", "a"): identity("userId", "a"),
            ("ID_VERIFICATIONS", "w"): identity("waliId", "w"),
        }
        self.relation = {"userId": "a", "waliId": "w", "status": "verified"}
        self.rows = [snapshot("a_w", self.relation)]
        self.relations = MagicMock()
        self.db.collection.side_effect = self.collection

    def collection(self, name):
        self.assertIn(name, {"USER_INFO", "QAS", "ID_VERIFICATIONS"})
        def read(key, transaction):
            self.assertIs(transaction, self.tx)
            return snapshot(key, self.docs.get((name, key)))
        return SimpleNamespace(document=lambda key: SimpleNamespace(
            get=lambda transaction: read(key, transaction)))

    def source(self):
        self.relations.limit.return_value.get.return_value = self.rows
        result = read_network_source(self.db, "a", self.tx, self.relations)
        self.relations.limit.assert_called_with(2)
        self.relations.limit.return_value.get.assert_called_with(transaction=self.tx)
        return result

    def test_verifications_and_version_fence(self):
        before = self.source()
        self.assertTrue(before["eligible"])
        self.rows = [snapshot("a_w2", {**self.relation, "waliId": "w2"})]
        self.docs["ID_VERIFICATIONS", "w2"] = identity("waliId", "w2")
        after = self.source()
        self.assertTrue(after["eligible"])
        self.assertNotEqual(before["versions"], after["versions"])
        del self.docs["ID_VERIFICATIONS", "w2"]
        revoked = self.source()
        self.assertFalse(revoked["eligible"])
        self.assertNotEqual(after["versions"], revoked["versions"])

    def test_invalid_ambiguous_or_self_relationship_is_excluded(self):
        valid = self.rows[0]
        for rows in ([], [valid, valid], [snapshot("a", self.relation)],
                     [snapshot("a_w", {**self.relation, "userId": "other"})],
                     [snapshot("a_a", {**self.relation, "waliId": "a"})],
                     [snapshot("a_w", {**self.relation, "status": "revoked"})]):
            with self.subTest(rows=rows):
                self.rows = rows
                self.assertFalse(self.source()["eligible"])

    def test_verification_bound_to_both_subjects(self):
        for key, field in (("a", "userId"), ("w", "waliId")):
            original = self.docs["ID_VERIFICATIONS", key]
            for change in ({field: "wrong"}, {"status": "pending"}):
                self.docs["ID_VERIFICATIONS", key] = {**original, **change}
                self.assertFalse(self.source()["eligible"])
            self.docs["ID_VERIFICATIONS", key] = original

    def test_signup_and_referral_do_not_confer_consent(self):
        for matching in (None, {}, {"enabled": True}, {"enabled": True, "consentVersion": "old"},
                         {"enabled": False, "consentVersion": CONSENT_VERSION}):
            self.profile.update({"matching": matching, "referral": "synthetic", "communityId": "test"})
            self.assertFalse(self.source()["eligible"])

    def test_adult_and_discovery_checks_are_independent(self):
        for field in ({"privacy": {"discoverable": False}},
                      {"matchingPaused": True}, {"userMetadata": {"isDeleted": True}}):
            self.docs["USER_INFO", "a"] = {**self.profile, **field}
            self.assertFalse(self.source()["eligible"])

    def test_only_verified_age_is_used_for_preferences_and_metadata(self):
        for reported in (None, 17, 46):
            self.profile.update(age=reported, demographics={"age": 42})
            source = self.source()
            self.assertTrue(source["eligible"])
            self.assertEqual(build_match_metadata(source["profile"])["age"], 27)
            self.assertEqual(source["identity"], {"status": "verified"})

    def test_missing_legacy_forged_and_underage_proofs_are_excluded(self):
        for key in ("a", "w"):
            original = self.docs["ID_VERIFICATIONS", key]
            for change in ({"ageProof": None}, {"sessionId": "vs_different"},
                           {"environment": "live"}, {"policy": "legacy"}, {"provider": "other"},
                           {"userId": "a", "waliId": "w"}):
                self.docs["ID_VERIFICATIONS", key] = {**original, **change}
                self.assertFalse(self.source()["eligible"])
            for change in ({"years": 17}, {"years": "26"}, {"years": 120}, {"years": 26.5},
                           {"checkedAt": None}, {"checkedAt": datetime.now(timezone.utc) + timedelta(days=1)}):
                self.docs["ID_VERIFICATIONS", key] = {
                    **original, "ageProof": {**original["ageProof"], **change}}
                self.assertFalse(self.source()["eligible"])
            self.docs["ID_VERIFICATIONS", key] = original
        del os.environ["JM_IDENTITY_ENVIRONMENT"]
        self.assertFalse(self.source()["eligible"])

    def test_direct_and_referred_profiles_have_identical_matching_rules(self):
        other = {"id": "b", "gender": "female", "age": 28, "lookingFor": ["male"]}
        verified = {"status": "verified"}
        expected = build_match_metadata(self.profile)
        for channel in ("student", "imam", None):
            self.profile.update({"channel": channel, "communityId": "different", "campaign": "never-index"})
            source = self.source()
            self.assertTrue(source["eligible"])
            self.assertEqual(build_match_metadata(source["profile"]), expected)
            self.assertTrue(is_candidate_hard_eligible(source["profile"], other, verified, verified))
            self.assertFalse(is_candidate_hard_eligible(
                source["profile"], {**other, "blockedUserIds": ["a"]}, verified, verified))
