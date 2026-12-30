from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import TestCase

from supervision import PresenceGate
from video_authorization import (
    MatchVideoAuthorizationError, approval_roles, current_day, member_stamp, parse_supervised_video_request, room_name,
    verified_contact,
)


class SupervisedVideoAuthorizationTests(TestCase):
    def setUp(self):
        self.revision = "a" * 64
        self.approved = {
            "members": ["a", "b"], "walis": ["c", "d"], "revision": self.revision,
            "acceptedBy": ["b", "a"], "approvedBy": ["c", "d"], "notify": [],
        }

    def test_verified_contact_matches_email_and_phone_introduction_rules(self):
        phone = {"firebase": {"sign_in_provider": "phone"}, "phone_number": "+12025550123"}
        self.assertTrue(verified_contact(phone))
        self.assertTrue(verified_contact({"email_verified": True}))
        for invalid in (
            None, {}, [], {"email_verified": "true"}, {"email_verified": 1},
            {"firebase": None, "email_verified": True},
            {"firebase": {"sign_in_provider": "anonymous"}, "email_verified": True},
            {**phone, "firebase": {"sign_in_provider": "password"}}, {"phone_number": phone["phone_number"]},
        ):
            self.assertFalse(verified_contact(invalid))
        for bad in (None, 42, "12025550123", "+00000000", "+1234567", "+1234567890123456", "+1٢٣٤٥٦٧٨", "+12025550123\n"):
            self.assertFalse(verified_contact({**phone, "phone_number": bad}))

    def test_only_revision_allowed(self):
        self.assertEqual(parse_supervised_video_request({"revision": self.revision}), self.revision)
        for payload in (None, {}, {"revision": "late"}, {"revision": self.revision, "slot": 2},
                        {"matchId": "abc"}, {"matchedUserId": "b"}, {"revision": ["a"]}):
            with self.assertRaises(MatchVideoAuthorizationError):
                parse_supervised_video_request(payload)

    def test_no_legacy_or_ambiguous_admission(self):
        self.assertEqual(approval_roles(self.approved, self.revision), ("a", "b", "c", "d"))
        for change in ({"revision": "b" * 64}, {"closed": "unmatched"}, {"approvedBy": ["d"]},
                       {"approvedBy": ["c", "c"]}, {"acceptedBy": ["a"]}, {"acceptedBy": "ab"},
                       {"walis": ["a", "d"], "approvedBy": ["a", "d"]},
                       {"notify": None}, {"notify": ["a", "a"]}, {"notify": ["c"]}, {"notify": [[]]},
                       {"members": ["a", "a"], "acceptedBy": ["a", "a"]}):
            with self.assertRaises(MatchVideoAuthorizationError):
                approval_roles({**self.approved, **change}, self.revision)
        legacy = {"matches": [{"status": "accepted", "acceptance": {"waliId": "c"}}]}
        with self.assertRaises(MatchVideoAuthorizationError):
            approval_roles(legacy, self.revision)

    def test_stamp_requires_each_role_and_profile_owner(self):
        now = datetime.now(timezone.utc)

        def snapshot(key, **data):
            return SimpleNamespace(id=key, to_dict=lambda: data, update_time=now)

        link = snapshot("a_c", userId="a", waliId="c")
        proof = {"checkedAt": now}
        docs = {
            ("QAS", "a"): snapshot("a", userId="a"),
            ("USER_INFO", "a"): snapshot("a", userId="a"),
            ("USER_INFO", "c"): snapshot("c", userId="c"),
            ("WALI_INFO", "c"): snapshot("c", waliId="c"),
            ("ID_VERIFICATIONS", "a"): snapshot("a", userId="a", ageProof=proof),
            ("ID_VERIFICATIONS", "c"): snapshot("c", waliId="c", ageProof=proof),
        }
        self.assertEqual(len(member_stamp("a", "b", link, docs, now)), 64)
        for key in docs:
            for replacement in (None, snapshot(key[1], userId="other", waliId="other", ageProof=proof)):
                with self.subTest(key=key), self.assertRaises(MatchVideoAuthorizationError):
                    member_stamp("a", "b", link, {**docs, key: replacement}, now)
        both = snapshot("c", userId="c", waliId="c", ageProof=proof)
        with self.assertRaises(MatchVideoAuthorizationError):
            member_stamp("a", "b", link, {**docs, ("ID_VERIFICATIONS", "c"): both}, now)

    def test_clock_boundaries(self):
        checked = datetime(2028, 2, 29, 23, 59, 59, tzinfo=timezone.utc)
        proof = {"ageProof": {"checkedAt": checked}}
        self.assertEqual(current_day(proof, checked), 0)
        self.assertEqual(current_day(proof, checked + timedelta(seconds=1)), 1)
        for at in (checked - timedelta(seconds=1), checked + timedelta(days=365)):
            with self.assertRaises(MatchVideoAuthorizationError):
                current_day(proof, at)

    def test_malformed_evidence_cannot_authorize(self):
        for value in (None, {}, {"ageProof": []}, {"ageProof": {"checkedAt": 1}}):
            with self.assertRaises(MatchVideoAuthorizationError):
                current_day(value, datetime.now(timezone.utc))

    def test_rooms_are_distinct_and_bound_to_revision(self):
        rooms = {room_name(self.revision, slot) for slot in range(4)}
        self.assertEqual(len(rooms), 4)
        self.assertTrue(rooms.isdisjoint({room_name("b" * 64, slot) for slot in range(4)}))

    def test_losing_either_wali_or_participant_ends_bridging(self):
        for slot in range(4):
            gate = PresenceGate(lambda: 100)
            self.assertFalse(gate.allow(range(4)))
            gate.renew(100)
            three = set(range(4)) - {slot}
            self.assertFalse(gate.allow(three))
            self.assertTrue(gate.allow(range(4)))
            self.assertFalse(gate.allow(three))
            gate.renew(100)
            self.assertFalse(gate.allow(range(4)))

    def test_duplicate_presence_and_stalled_authorization(self):
        now = [10]
        gate = PresenceGate(lambda: now[0])
        gate.renew(10)
        self.assertFalse(gate.allow([0, 1, 2, 2]))
        self.assertTrue(gate.allow(range(4)))
        now[0] += 5
        self.assertFalse(gate.allow(range(4)))
        gate.renew(now[0])
        self.assertFalse(gate.allow(range(4)))
        other = PresenceGate(lambda: now[0])
        other.renew(now[0] - 6)
        self.assertFalse(other.allow(range(4)))
