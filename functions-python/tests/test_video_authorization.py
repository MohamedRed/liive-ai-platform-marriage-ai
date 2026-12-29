from datetime import datetime, timedelta, timezone
from unittest import TestCase

from supervision import PresenceGate
from video_authorization import (
    MatchVideoAuthorizationError, approval_roles, current_day, parse_supervised_video_request, room_name,
)


class SupervisedVideoAuthorizationTests(TestCase):
    def setUp(self):
        self.revision = "a" * 64
        self.approved = {
            "members": ["a", "b"], "walis": ["c", "d"], "revision": self.revision,
            "acceptedBy": ["b", "a"], "approvedBy": ["c", "d"],
        }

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
                       {"members": ["a", "a"], "acceptedBy": ["a", "a"]}):
            with self.assertRaises(MatchVideoAuthorizationError):
                approval_roles({**self.approved, **change}, self.revision)
        legacy = {"matches": [{"status": "accepted", "acceptance": {"waliId": "c"}}]}
        with self.assertRaises(MatchVideoAuthorizationError):
            approval_roles(legacy, self.revision)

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
