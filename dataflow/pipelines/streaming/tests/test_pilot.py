import json
from dataclasses import replace
from unittest import TestCase
from unittest.mock import MagicMock

from ..evaluation.pilot import Journey, Proposal, pilot_summary
from ..transforms.live_vector_registry import MAX_ACTIVE_USERS, VectorRegistry
from ..transforms.network_source import CONSENT_VERSION
from .test_network_source import preferences, snapshot


def source(user):
    return {"user": user, "identity": {"status": "verified"}, "eligible": True,
            "profile": {"id": user, "userId": user, "age": 25, "ageUpperBound": 26,
                        "preferences": preferences(), "matching": {"enabled": True, "consentVersion": CONSENT_VERSION}},
            "wali": {"status": "verified", "waliId": "wali" + user}}


class PilotTests(TestCase):
    def setUp(self):
        self.members = list(map(source, ("memberA", "memberB", "memberC")))
        self.members[2]["eligible"] = False
        self.members[2]["wali"] = {}
        self.journeys = [Journey("memberA", 10, "completed", 30), Journey("memberB", 10, "stopped", 50),
                         Journey("memberC", 4, "started")]
        both = ("memberA", "memberB")
        self.item = Proposal(both, both, ("walimemberB", "walimemberA"), True)

    def report(self, *items):
        return pilot_summary(self.members, self.journeys, items, registry_count=MAX_ACTIVE_USERS)

    def test_denominators_and_attribution_independence(self):
        result = self.report(self.item)
        self.assertEqual(2 / 3, result["mutual_eligibility_coverage"])
        self.assertEqual(1 / 3, result["dropoff_per_start"])
        self.assertEqual(1 / 3, result["completion_per_start"])
        self.assertEqual(30, result["median_time_to_first_proposal_ms"])
        self.assertEqual(1, result["without_first_proposal"])
        self.assertEqual(1, result["mutual_acceptances"])
        self.assertEqual(2, result["wali_approvals"])
        self.assertEqual(1, result["introductions"])
        self.members[0]["profile"]["referrer"] = "forbidden"
        self.members[1]["profile"]["campaign"] = "another"
        self.assertEqual(result, self.report(self.item))
        self.assertNotIn("memberA", json.dumps(result))

    def test_pause_and_block_remove_coverage(self):
        self.members[1]["profile"]["pairExclusions"] = ["memberA"]
        self.assertEqual(0, self.report()["mutual_eligibility_coverage"])
        with self.assertRaises(ValueError):
            self.report(self.item)
        self.members[1]["profile"]["matching"]["paused"] = True
        self.journeys.pop(1)
        self.assertEqual(2, self.report()["active_participants"])

    def test_duplicate_incomplete_or_out_of_order_data(self):
        for proposals in ((self.item, self.item), (replace(self.item, approved=()),),
                          (replace(self.item, accepted=("memberA",)),),
                          (replace(self.item, approved=("walimemberA",) * 2),)):
            with self.assertRaises(ValueError):
                self.report(*proposals)
        self.journeys.pop()
        with self.assertRaises(ValueError):
            self.report()
        self.assertIsNone(pilot_summary([], [], [], registry_count=0)["mutual_eligibility_coverage"])

    def test_vector_registry_counts_inactive_records_and_refuses_overflow(self):
        registry = VectorRegistry()
        registry.db = MagicMock()
        registry.catalog_ref = lambda: MagicMock(get=lambda: snapshot("catalog", {"revision": 1}))
        query = registry.db.collection.return_value.limit
        docs = [snapshot(str(i), {"eligible": False}) for i in range(200)]
        query.return_value.stream.return_value = docs
        self.assertEqual(registry.candidate_snapshot("owner", "recipe"), (1, {}))
        query.assert_called_once_with(201)
        docs.append(snapshot("extra", {"eligible": True}))
        with self.assertRaises(RuntimeError):
            registry.candidate_snapshot("owner", "recipe")
        with self.assertRaises(RuntimeError):
            pilot_summary([], [], [], registry_count=201)
