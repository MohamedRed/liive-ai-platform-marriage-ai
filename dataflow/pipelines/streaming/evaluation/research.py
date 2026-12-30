"""Offline evidence audit. No participant reader, model fitting or training authorization."""
from collections import Counter
from dataclasses import dataclass
from math import isfinite
from statistics import fmean
import re


@dataclass(frozen=True)
class Protocol:
    consent_version: str
    cutoff: int
    as_of: int
    min_pairs_per_split: int
    min_per_outcome: int
    reference_shares: tuple[tuple[str, float], ...]
    allowed_deviation: float


@dataclass(frozen=True)
class Grant:
    subject: str
    receipt: str
    version: str
    granted_at: int
    expires_at: int
    revoked_at: int | None


@dataclass(frozen=True)
class Observation:
    subjects: tuple[str, str]
    consent_versions: tuple[str, str]
    grant_receipts: tuple[str, str]
    provenance: str
    stratum: str
    predicted_at: int
    observed_at: int
    reports: tuple[str, str]
    simple_probability: float
    incumbent_probability: float


def _number(value):
    return type(value) in (int, float) and isfinite(value) and 0 <= value <= 1


def _positive(value):
    return type(value) is int and value > 0


def _reference(protocol):
    shares = dict(protocol.reference_shares)
    if (not isinstance(protocol.consent_version, str) or not re.fullmatch(r"research-v[1-9][0-9]*", protocol.consent_version)
            or not all(map(_positive, (protocol.cutoff, protocol.as_of, protocol.min_pairs_per_split,
                                       protocol.min_per_outcome)))
            or protocol.cutoff >= protocol.as_of or not _number(protocol.allowed_deviation)
            or protocol.allowed_deviation == 1 or len(shares) < 2 or len(shares) != len(protocol.reference_shares)
            or any(not isinstance(k, str) or not k or not _number(v) or v == 0 for k, v in shares.items())
            or abs(sum(shares.values()) - 1) > 1e-9):
        raise ValueError("Incomplete study design")
    return shares


def _split(row, protocol):
    if (not _positive(row.predicted_at) or not _positive(row.observed_at)
            or not row.predicted_at < row.observed_at <= protocol.as_of):
        raise ValueError("Missing or out-of-order observation")
    if row.observed_at < protocol.cutoff:
        return "development"
    if row.predicted_at >= protocol.cutoff:
        return "holdout"
    raise ValueError("Observation crosses the time boundary")


def _check_consent(row, grants, protocol, checked_at, subjects, receipts):
    if (row.consent_versions != (protocol.consent_version,) * 2
            or not isinstance(row.grant_receipts, tuple) or len(row.grant_receipts) != 2):
        raise ValueError("Missing separate research consent")
    if not isinstance(row.subjects, tuple) or len(row.subjects) != 2:
        raise ValueError("Missing pair")
    for subject, receipt in zip(row.subjects, row.grant_receipts):
        if (not isinstance(subject, str) or not subject or subject.strip() != subject or subject in subjects
                or not isinstance(receipt, str) or not receipt or receipt.strip() != receipt or receipt in receipts):
            raise ValueError("Invalid or repeated participant or receipt")
        grant = grants.get(subject)
        if (not isinstance(grant, Grant) or grant.subject != subject or grant.receipt != receipt
                or grant.version != protocol.consent_version or grant.revoked_at is not None
                or not _positive(grant.granted_at) or not _positive(grant.expires_at)
                or not grant.granted_at <= row.predicted_at < checked_at < grant.expires_at):
            raise ValueError("Missing, replaced, expired or withdrawn research grant")
        subjects.add(subject)
        receipts.add(receipt)


def _audit_split(rows, protocol, shares):
    counts = Counter(row.stratum for row in rows)
    if not rows or set(counts) != set(shares) or any(
            abs(counts[key] / len(rows) - share) > protocol.allowed_deviation for key, share in shares.items()):
        raise ValueError("Representation outside reviewed limits")
    if len(rows) < protocol.min_pairs_per_split:
        raise ValueError("Insufficient pairs")
    labels = []
    for row in rows:
        if row.provenance != "verified-mutual-report" or row.reports not in (
                ("married", "married"), ("ended", "ended")):
            raise ValueError("Outcome lacks two concordant first-party reports")
        if not _number(row.simple_probability) or not _number(row.incumbent_probability):
            raise ValueError("Missing frozen baseline prediction")
        labels.append(int(row.reports[0] == "married"))
    if min(labels.count(0), labels.count(1)) < protocol.min_per_outcome:
        raise ValueError("Insufficient observed class support")

    def brier(field):
        return fmean((getattr(row, field) - label) ** 2 for row, label in zip(rows, labels))

    return {"pairs": len(rows), "simple_brier": brier("simple_probability"),
            "incumbent_brier": brier("incumbent_probability")}


def audit(protocol, observations, current_research_grants, *, checked_at):
    """Check both time splits against a predeclared protocol. Always require independent review."""
    shares = _reference(protocol)
    if not _positive(checked_at) or checked_at < protocol.as_of:
        raise ValueError("Audit predates the observation period")
    subjects, receipts = set(), set()
    split = {"development": [], "holdout": []}
    for row in observations:
        name = _split(row, protocol)
        _check_consent(row, current_research_grants, protocol, checked_at, subjects, receipts)
        split[name].append(row)
    return {name: _audit_split(rows, protocol, shares) for name, rows in split.items()}
