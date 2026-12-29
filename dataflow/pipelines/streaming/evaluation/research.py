"""Offline evidence audit. No participant reader, model fitting or training authorization."""
from collections import Counter
from dataclasses import dataclass
from math import isfinite
from statistics import fmean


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
class Observation:
    subjects: tuple[str, str]
    consent_versions: tuple[str, str]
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
    if (not isinstance(protocol.consent_version, str) or not protocol.consent_version.startswith("research-v")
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


def _audit_split(rows, subjects, grants, protocol, shares):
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
        if row.consent_versions != (protocol.consent_version,) * 2:
            raise ValueError("Missing separate research consent")
        if not isinstance(row.subjects, tuple) or len(row.subjects) != 2:
            raise ValueError("Missing pair")
        for key in row.subjects:
            if (not isinstance(key, str) or not key or key != key.strip() or key in subjects
                    or grants.get(key) != protocol.consent_version):
                raise ValueError("Repeated participant or withdrawn consent")
            subjects.add(key)
        if not _number(row.simple_probability) or not _number(row.incumbent_probability):
            raise ValueError("Missing frozen baseline prediction")
        labels.append(int(row.reports[0] == "married"))
    if min(labels.count(0), labels.count(1)) < protocol.min_per_outcome:
        raise ValueError("Insufficient observed class support")

    def brier(field):
        return fmean((getattr(row, field) - label) ** 2 for row, label in zip(rows, labels))

    return {"pairs": len(rows), "simple_brier": brier("simple_probability"),
            "incumbent_brier": brier("incumbent_probability")}


def audit(protocol, observations, current_research_grants):
    """Check both time splits against a predeclared protocol. Always require independent review."""
    shares = _reference(protocol)
    split = {"development": [], "holdout": []}
    for row in observations:
        split[_split(row, protocol)].append(row)
    subjects = set()
    return {name: _audit_split(rows, subjects, current_research_grants, protocol, shares)
            for name, rows in split.items()}
