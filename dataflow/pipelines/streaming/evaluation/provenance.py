"""Offline verification of detached study attestations against independently supplied public keys."""
from dataclasses import asdict, dataclass
import json
from secrets import token_hex

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .research import Grant, Observation, Protocol, audit


@dataclass(frozen=True)
class Authorities:
    reviewer: bytes
    forecaster: bytes
    registry: bytes
    reporters: dict[str, bytes]


@dataclass(frozen=True)
class Design:
    protocol: Protocol
    reviewed_at: int
    signature: bytes


@dataclass(frozen=True)
class Evidence:
    row: Observation
    forecast: bytes
    reported_at: tuple[int, int]
    reports: tuple[bytes, bytes]


def message(purpose, protocol, reviewed_at, payload):
    """Versioned Python encoding for this exercise. No key material in the signed data."""
    body = ["jm-study-v1", purpose, asdict(protocol), reviewed_at, payload]
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def forecast_message(design, row):
    return message("forecast", design.protocol, design.reviewed_at, {
        name: getattr(row, name) for name in (
            "subjects", "consent_versions", "grant_receipts", "stratum", "predicted_at",
            "simple_probability", "incumbent_probability",
        )
    })


def report_message(design, row, forecast, slot, when):
    return message("report", design.protocol, design.reviewed_at, {
        "subjects": row.subjects, "slot": slot, "outcome": row.reports[slot], "reported_at": when,
        "forecast_receipt": forecast.hex(),
    })


def grants_message(design, grants, checked_at, challenge):
    return message("current-grants", design.protocol, design.reviewed_at, {
        "challenge": challenge, "checked_at": checked_at,
        "grants": {subject: asdict(value) for subject, value in grants.items()},
    })


def require(condition):
    if not condition:
        raise ValueError("Invalid study evidence")


def verify(public, signature, data):
    require(type(public) is bytes and type(signature) is bytes)
    Ed25519PublicKey.from_public_bytes(public).verify(signature, data)


def _records(design, evidence, keys):
    rows = []
    used = {keys.reviewer, keys.forecaster, keys.registry}
    require(len(used) == 3)
    for record in evidence:
        row = record.row
        require(isinstance(row, Observation) and type(row.predicted_at) is int
                and design.reviewed_at < row.predicted_at)
        verify(keys.forecaster, record.forecast, forecast_message(design, row))
        require(all(type(pair) is tuple and len(pair) == 2 for pair in (
            row.subjects, row.reports, record.reported_at, record.reports)))
        for slot, subject in enumerate(row.subjects):
            public = keys.reporters[subject]
            require(public not in used)
            used.add(public)
            when = record.reported_at[slot]
            require(type(when) is int and row.predicted_at < when)
            verify(public, record.reports[slot], report_message(design, row, record.forecast, slot, when))
        require(row.observed_at == max(record.reported_at))
        rows.append(row)
    return rows


def verified_audit(design, evidence, authorities, refresh_grants, *, checked_at):
    """Request a new signed snapshot for each audit. Return aggregate diagnostics only."""
    try:
        require(isinstance(design.protocol, Protocol) and type(design.reviewed_at) is int
                and 0 < design.reviewed_at < design.protocol.cutoff)
        require(type(checked_at) is int and checked_at >= design.protocol.as_of)
        verify(authorities.reviewer, design.signature,
               message("protocol", design.protocol, design.reviewed_at, {}))
        rows = _records(design, evidence, authorities)
        subjects = {uid for row in rows for uid in row.subjects}
        require(subjects and len(subjects) == 2 * len(rows))
        challenge = token_hex(32)
        snapshot, receipt = refresh_grants(challenge)
        grants = dict(snapshot)
        require(subjects == grants.keys() and all(isinstance(value, Grant) for value in grants.values()))
        verify(authorities.registry, receipt, grants_message(design, grants, checked_at, challenge))
    except (InvalidSignature, TypeError, ValueError, KeyError, AttributeError, IndexError, OverflowError):
        raise ValueError("Unverified study evidence") from None
    return {"training_allowed": False, "metrics": audit(design.protocol, rows, grants, checked_at=checked_at)}
