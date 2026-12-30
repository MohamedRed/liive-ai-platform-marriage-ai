"""Credential-free examples of shared-network enrollment and revocation."""

import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from ..transforms.eligibility import build_match_metadata, is_candidate_hard_eligible
from ..transforms.network_source import CONSENT_VERSION, read_network_source, eligible_pair
from ..transforms.proposal_versions import member_stamp


def preferences(home="uppsala", radius=100):
    return {"ageRange": {"min": 18, "max": 119}, "geography": {
        "home": home, "maxDistanceKm": radius, "relocateTo": [], "acceptIncoming": False}}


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
        self.profile = {"preferences": preferences(), "userId": "a", "age": 27, "gender": "male", "lookingFor": ["female"],
                        "matching": {"enabled": True, "consentVersion": CONSENT_VERSION}}
        self.docs = {
            ("QAS", "a"): {"userId": "a", "questions": {}},
            ("USER_INFO", "a"): self.profile,
            ("USER_INFO", "w"): {"userId": "w"},
            ("WALI_INFO", "w"): {"waliId": "w"},
            ("ID_VERIFICATIONS", "a"): identity("userId", "a"),
            ("ID_VERIFICATIONS", "w"): identity("waliId", "w"),
        }
        self.relation = {"userId": "a", "waliId": "w", "status": "verified"}
        self.rows = [snapshot("a_w", self.relation)]
        self.relations = MagicMock()
        self.db.collection.side_effect = self.collection

    def collection(self, name):
        self.assertIn(name, {"USER_INFO", "QAS", "ID_VERIFICATIONS", "MATCH_EXCLUSIONS", "WALI_INFO"})
        def read(key, transaction):
            self.assertIs(transaction, self.tx)
            return snapshot(key, self.docs.get((name, key)))
        return SimpleNamespace(document=lambda key: SimpleNamespace(
            get=lambda transaction: read(key, transaction)))

    def source(self, now=None):
        self.relations.limit.return_value.get.return_value = self.rows
        result = read_network_source(self.db, "a", self.tx, self.relations, now=now)
        self.relations.limit.assert_called_with(2)
        self.relations.limit.return_value.get.assert_called_with(transaction=self.tx)
        return result

    def test_verifications_and_version_fence(self):
        before = self.source()
        self.assertTrue(before["eligible"])
        self.rows = [snapshot("a_w2", {**self.relation, "waliId": "w2"})]
        self.docs["ID_VERIFICATIONS", "w2"] = identity("waliId", "w2")
        self.docs["USER_INFO", "w2"] = {"userId": "w2"}
        self.docs["WALI_INFO", "w2"] = {"waliId": "w2"}
        after = self.source()
        self.assertTrue(after["eligible"])
        self.assertNotEqual(before["versions"], after["versions"])
        del self.docs["ID_VERIFICATIONS", "w2"]
        revoked = self.source()
        self.assertFalse(revoked["eligible"])
        self.assertNotEqual(after["versions"], revoked["versions"])

    def test_matching_uses_only_explicit_server_confirmations(self):
        from uuid import uuid4
        valid = {"question": "Fictional question", "answer": "Fictional answer",
                 "revision": str(uuid4()), "confirmedAt": datetime.now(timezone.utc),
                 "source": "voice", "layer": 3, "extra": "never-forward"}
        rows = {"confirmed": valid, "edit": {**valid, "source": "profile"}}
        for field, value in (("confirmedAt", True), ("source", "worker"), ("revision", "legacy"),
                             ("answer", "  "), ("question", None)):
            rows[field] = {**valid, field: value}
        for key in ("__proto__", "constructor", "hasOwnProperty", "x.y"):
            rows[key] = valid
        for layer in (None, True, 0, 6, "3"):
            rows[f"layer{layer}"] = {**valid, "layer": layer}
        rows["oversize"] = {**valid, "answer": "𝕒" * 1001}
        rows["legacy"] = {"question": "Q", "answer": "A"}
        self.docs["QAS", "a"]["questions"] = rows
        questions = self.source()["questions"]
        self.assertEqual(set(questions), {"confirmed", "edit"})
        self.assertNotIn("extra", questions["confirmed"])

    def test_conflicting_role_and_deleted_wali_profile_are_not_eligible(self):
        self.docs["WALI_INFO", "a"] = {"waliId": "a"}
        self.assertFalse(self.source()["eligible"])
        del self.docs["WALI_INFO", "a"]
        for profile in (None, {}, {"userId": "wrong"}, {"userId": "w", "status": "suspended"},
                        {"userId": "w", "userMetadata": {"isDeleted": True}}):
            with self.subTest(profile=profile):
                self.docs["USER_INFO", "w"] = profile
                self.assertFalse(self.source()["eligible"])

    def test_wali_account_and_four_distinct_roles_required(self):
        a = self.source()
        b = {**a, "user": "b", "profile": {**a["profile"], "id": "b", "userId": "b",
             "gender": "female", "lookingFor": ["male"]}}
        for wali in ("a", "b", "w", None):
            self.assertFalse(eligible_pair(a, {**b, "wali": {**b["wali"], "waliId": wali}}))
        b["wali"] = {**b["wali"], "waliId": "w2"}
        self.assertTrue(eligible_pair(a, b))
        self.docs["MATCH_EXCLUSIONS", "a"] = {"excluded": ["b"]}
        changed = self.source()
        self.assertNotEqual(a["versions"], changed["versions"])
        self.assertEqual(member_stamp("a", a["versions"]), member_stamp("a", changed["versions"]))
        self.assertFalse(eligible_pair(changed, b))
        self.assertFalse(eligible_pair(b, changed))
        for account in (None, {"waliId": "other"}, {"waliId": "w", "userMetadata": {"isDeleted": True}}):
            self.docs["WALI_INFO", "w"] = account
            self.assertFalse(self.source()["eligible"])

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
            self.assertEqual(source["profile"]["age"], 27)
            self.assertNotIn("age", build_match_metadata(source["profile"]))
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
        other = {"preferences": preferences(), "ageUpperBound": 28, "id": "b", "gender": "female", "age": 28, "lookingFor": ["male"]}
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

    def test_utc_window_rejects_uncertain_boundaries_and_fences_clock_changes(self):
        checked = datetime(2028, 2, 29, 23, 59, 59, tzinfo=timezone.utc)
        for key in ("a", "w"):
            self.docs["ID_VERIFICATIONS", key]["ageProof"]["checkedAt"] = checked
        self.profile.update(age=24, ageUpperBound=24, dob="2000-01-01")
        self.assertFalse(self.source(checked - timedelta(microseconds=1))["eligible"])
        today = self.source(checked)
        tomorrow = self.source(checked + timedelta(seconds=1))
        self.assertTrue(today["eligible"] and tomorrow["eligible"])
        self.assertNotEqual(today["versions"], tomorrow["versions"])
        self.assertEqual(today["profile"]["ageUpperBound"], 27)
        self.assertEqual(tomorrow["profile"]["ageUpperBound"], 28)
        other = {**today["profile"], "id": "B", "gender": "female", "lookingFor": ["male"],
                 "preferences": {**preferences(), "ageRange": {"min": 27, "max": 27}}}
        for source, allowed in ((today, True), (tomorrow, False)):
            self.check_pair(source["profile"], other, allowed)
        other["preferences"]["ageRange"]["max"] = 28
        self.check_pair(tomorrow["profile"], other, True)
        other["preferences"]["ageRange"]["min"] = 28
        self.check_pair(tomorrow["profile"], other, False)
        boundary = datetime(2029, 2, 28, tzinfo=timezone.utc)
        self.assertTrue(self.source(boundary - timedelta(microseconds=1))["eligible"])
        self.assertFalse(self.source(boundary)["eligible"])
        self.assertNotEqual(tomorrow["versions"], self.source(boundary)["versions"])
        self.docs["ID_VERIFICATIONS", "a"]["ageProof"]["checkedAt"] = boundary
        self.assertFalse(self.source(boundary)["eligible"])

    def check_pair(self, first, second, expected):
        verified = {"status": "verified"}
        for left, right in ((first, second), (second, first)):
            self.assertEqual(is_candidate_hard_eligible(left, right, verified, verified), expected)

    def test_reciprocal_distance_and_explicit_direction_of_move(self):
        from ..transforms.eligibility import build_pinecone_hard_filter
        a = self.source()["profile"]
        b = {**a, "id": "Candidate", "gender": "female", "lookingFor": ["male"],
             "preferences": preferences("stockholm", 64)}
        here, there = a["preferences"]["geography"], b["preferences"]["geography"]
        here["maxDistanceKm"] = 64
        self.check_pair(a, b, True)
        here["maxDistanceKm"] = 63
        self.check_pair(a, b, False)
        here.update(relocateTo=["stockholm"], acceptIncoming=True)
        self.check_pair(a, b, False)
        there["acceptIncoming"] = True
        self.check_pair(a, b, True)
        self.check_pair({**a, "blockedUserIds": [], "safety": {"blockedUserIds": ["Candidate"]}}, b, False)
        self.check_pair({**a, "matchingPaused": True}, b, False)
        self.assertNotIn("country", build_pinecone_hard_filter({"country": "Sweden"}, "attribute"))

    def test_invalid_or_missing_constraints_fail_closed(self):
        for value in (None, {}, "sweden", {"ageRange": {"min": 18}},
                      {**preferences(), "ageRange": {"min": 32, "max": 31}},
                      {**preferences(), "ageRange": {"min": "18", "max": 34}}):
            self.profile["preferences"] = value
            self.assertFalse(self.source()["eligible"])
        for change in ({"acceptIncoming": 1}, {"home": []}, {"home": "unknown"},
                       {"relocateTo": ["uppsala"]}, {"maxDistanceKm": True},
                       {"maxDistanceKm": -1}, {"maxDistanceKm": float("nan")}):
            self.profile["preferences"] = preferences()
            self.profile["preferences"]["geography"].update(change)
            self.assertFalse(self.source()["eligible"])
