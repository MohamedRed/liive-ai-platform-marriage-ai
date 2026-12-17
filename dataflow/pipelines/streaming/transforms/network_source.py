"""Shared-network source snapshots for adaptive matching.

The relationship writer keys records by participant and wali. Resolve by the
verified relationship's fields, reject ambiguity, and fence both identities.
No campaign or referral read belongs in the matching transaction.
"""

from hashlib import sha256

from .eligibility import is_profile_matchable, profile_age, verification_is_verified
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


def read_network_source(db, user, transaction, relations):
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
    eligible = bool(
        network_opted_in(profile)
        and is_profile_matchable(profile)
        and (profile_age(profile) or 0) >= 18
        and identity.get("userId") == user and verification_is_verified(identity)
        and relation and wali_identity.get("waliId") == wali["waliId"]
        and verification_is_verified(wali_identity)
    )
    return {
        "user": user, "versions": versions, "questions": questions, "profile": profile,
        "identity": identity, "wali": wali, "eligible": eligible,
    }
