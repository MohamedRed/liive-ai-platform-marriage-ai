"""Ephemeral keys and in-memory arithmetic fixtures only."""
from dataclasses import replace
from unittest import TestCase

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ..evaluation.provenance import (
    Authorities, Design, Evidence, forecast_message, grants_message, message, report_message, verified_audit,
)
from .test_research import example


def public(key):
    return key.public_key().public_bytes_raw()


class StudyProvenanceTests(TestCase):
    def setUp(self):
        protocol, self.rows, self.grants = example()
        self.reviewer, self.forecaster, self.registry = [Ed25519PrivateKey.generate() for _ in range(3)]
        self.people = {subject: Ed25519PrivateKey.generate() for subject in self.grants}
        self.authorities = Authorities(public(self.reviewer), public(self.forecaster), public(self.registry),
                                       {uid: public(key) for uid, key in self.people.items()})
        self.design = Design(protocol, 1, self.reviewer.sign(message("protocol", protocol, 1, {})))
        self.evidence = [self.sign(row) for row in self.rows]

    def sign(self, row, times=None):
        forecast = self.forecaster.sign(forecast_message(self.design, row))
        times = times or (row.observed_at,) * 2
        reports = tuple(self.people[uid].sign(report_message(self.design, row, forecast, slot, times[slot]))
                        for slot, uid in enumerate(row.subjects))
        return Evidence(row, forecast, times, reports)

    def fresh(self, challenge):
        return self.grants, self.registry.sign(grants_message(self.design, self.grants, 21, challenge))

    def check(self, refresh=None):
        return verified_audit(self.design, self.evidence, self.authorities, refresh or self.fresh, checked_at=21)

    def test_only_aggregate_results_and_no_training(self):
        result = self.check()
        self.assertEqual(set(result), {"training_allowed", "metrics"})
        self.assertIs(result["training_allowed"], False)
        for value in result["metrics"].values():
            self.assertEqual(value, {"pairs": 2, "simple_brier": 0.25, "incumbent_brier": 0.3125})

    def test_protocol_and_predictions_are_bound_before_observation(self):
        design = self.design
        self.design = replace(design, protocol=replace(design.protocol, min_pairs_per_split=1))
        with self.assertRaisesRegex(ValueError, "Unverified"):
            self.check()
        self.design = design
        old = self.evidence[0]
        for patch in (dict(simple_probability=0.1), dict(incumbent_probability=0.3),
                      dict(stratum="B"), dict(predicted_at=1), dict(observed_at=4),
                      dict(reports=("ended", "ended")), dict(grant_receipts=("other", "r4"))):
            self.evidence[0] = replace(old, row=replace(old.row, **patch))
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "Unverified"):
                self.check()
        # Even another correctly signed forecast cannot inherit the original two declarations.
        other = self.sign(replace(old.row, simple_probability=0.1))
        self.evidence[0] = replace(other, reports=old.reports)
        with self.assertRaisesRegex(ValueError, "Unverified"):
            self.check()

    def test_verified_keys_and_two_separate_reports_are_required(self):
        first, second = self.evidence[:2]
        for replacement in [
            replace(first, reports=first.reports[::-1]), replace(first, reports=second.reports),
            replace(first, reports=first.reports[:1]), self.sign(first.row, (first.row.predicted_at, 3)),
            replace(first, reports=(b"", first.reports[1])),
        ]:
            self.evidence[0] = replacement
            with self.assertRaisesRegex(ValueError, "Unverified"):
                self.check()
        self.evidence[0] = first
        self.authorities = replace(self.authorities, reviewer=public(Ed25519PrivateKey.generate()))
        with self.assertRaisesRegex(ValueError, "Unverified"):
            self.check()

    def test_one_signer_cannot_fill_both_slots_or_be_the_forecaster(self):
        for other in (self.people["0"], self.forecaster):
            self.people["4"] = other
            self.authorities.reporters["4"] = public(other)
            self.evidence[0] = self.sign(self.rows[0])
            with self.assertRaisesRegex(ValueError, "Unverified"):
                self.check()

    def test_grant_attestation_requires_a_fresh_challenge_and_continuous_consent(self):
        captured = []

        def capture(challenge):
            captured.append(self.fresh(challenge))
            return captured[-1]

        self.check(capture)
        with self.assertRaisesRegex(ValueError, "Unverified"):
            self.check(lambda challenge: captured[0])
        with self.assertRaisesRegex(ValueError, "Unverified"):
            self.check(lambda challenge: (self.grants, self.registry.sign(
                grants_message(self.design, self.grants, 20, challenge))))
        self.grants["0"] = replace(self.grants["0"], revoked_at=21)
        with self.assertRaisesRegex(ValueError, "withdrawn"):
            self.check()
