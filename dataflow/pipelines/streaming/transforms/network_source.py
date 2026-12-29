"""Shared-network source snapshots for adaptive matching.

The relationship writer keys records by participant and wali. Resolve by the
verified relationship's fields, reject ambiguity, and fence both identities.
No campaign or referral read belongs in the matching transaction.
"""

import os
import re
from datetime import datetime, timezone
from hashlib import sha256

from .partner_preferences import valid_preferences
from .eligibility import is_profile_matchable
from .live_refresh_records import snapshot_data, snapshot_version
from ..common.definitions import COLLECTIONS

MARRIAGE = COLLECTIONS["MARRIAGE"]
CONSENT_VERSION = "unified-network-v1"


def network_opted_in(profile):
    matching = profile.get("matching") if profile else None
    return bool(
        isinstance(matching, dict)
        and matching.get("enabled") is True
        and matching.get("consentVersion") == CONSENT_VERSION
    )


def verified_age(identity, role, uid, now):
    """Accept only session-bound adult evidence in an explicitly selected environment."""
    proof = identity.get("ageProof")
    session = identity.get("sessionId")
    if (
        os.environ.get("JM_IDENTITY_ENVIRONMENT") != "sandbox"
        or identity.get("environment") != "sandbox"
        or identity.get("policy") != "stripe-document-v1"
        or identity.get("provider") != "stripe" or identity.get("status") != "verified"
        or identity.get(role) != uid or ("userId" in identity and "waliId" in identity)
        or not isinstance(session, str) or not re.fullmatch(r"vs_[a-zA-Z0-9]+", session)
        or not isinstance(proof, dict) or proof.get("sessionId") != session
    ):
        return None
    checked = proof.get("checkedAt")
    if not isinstance(checked, datetime) or checked.tzinfo is None or checked > now:
        return None
    years = proof.get("years")
    days = (now.date() - checked.astimezone(timezone.utc).date()).days
    if days >= 365 or type(years) is not int or not 18 <= years < 120:
        return None
    # A birthday can have occurred since the first UTC midnight. Retain
    # neither the birthday nor a next-birthday timestamp that reveals it.
    return years, years + int(days > 0)


def verified_relationship(user, rows):
    """Return one unambiguous relationship written under the canonical key."""
    if len(rows) != 1:
        return None
    row = rows[0]
    data = snapshot_data(row)
    wali = data.get("waliId")
    if (
        data.get("userId") != user or data.get("status") != "verified"
        or not isinstance(wali, str) or not wali or wali != wali.strip()
        or wali == user or "/" in wali or row.id != f"{user}_{wali}"
    ):
        return None
    return row


def read_network_source(db, user, transaction, relations, *, now=None):
    def read(name, key):
        return db.collection(name).document(key).get(transaction=transaction)

    qa_doc = read(MARRIAGE["QAS"], user)
    profile_doc = read(COLLECTIONS["USERS"]["USER_INFO"], user)
    identity_doc = read(MARRIAGE["IDENTITY_VERIFICATIONS"], user)
    profile = {**snapshot_data(profile_doc), "id": user} if profile_doc.exists else None
    identity = snapshot_data(identity_doc)
    questions = snapshot_data(qa_doc).get("questions", {})
    if not isinstance(questions, dict):
        raise ValueError("Invalid authoritative Q&A map")

    relation = verified_relationship(user, relations.limit(2).get(transaction=transaction))
    wali = snapshot_data(relation) if relation else {}
    wali_identity_doc = read(MARRIAGE["IDENTITY_VERIFICATIONS"], wali["waliId"]) if relation else None
    wali_identity = snapshot_data(wali_identity_doc) if wali_identity_doc else {}
    # Include the key as well as times. A reassignment in a single Firestore
    # commit can give two different relationship documents the same timestamp.
    versions = [snapshot_version(doc) for doc in (qa_doc, profile_doc, identity_doc)]
    versions.extend([
        sha256(relation.id.encode()).hexdigest() if relation else None,
        snapshot_version(relation) if relation else None,
        snapshot_version(wali_identity_doc) if wali_identity_doc else None,
    ])
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    bounds = verified_age(identity, "userId", user, now)
    guardian = verified_age(wali_identity, "waliId", wali["waliId"], now) if relation else None
    if profile is not None:
        profile["age"], profile["ageUpperBound"] = bounds or (None, None)
    eligible = bool(
        network_opted_in(profile) and profile.get("userId") == user
        and is_profile_matchable(profile) and valid_preferences(profile)
        and bounds and guardian
    )
    # Time changes eligibility without a Firestore write. Fence both expiry
    # and the first possible birthday in claims, vector pointers and recovery.
    versions.append("age-v1:%d:%d:%d" % (
        bool(bounds), bool(bounds and bounds[0] != bounds[1]), bool(guardian)))
    return {
        "user": user, "versions": versions, "questions": questions, "profile": profile,
        "identity": {"status": "verified"} if bounds else {},
        "wali": wali, "eligible": eligible,
    }
