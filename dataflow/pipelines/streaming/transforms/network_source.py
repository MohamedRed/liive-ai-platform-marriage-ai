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
from .eligibility import is_profile_active, is_profile_matchable
from .live_refresh_records import snapshot_data, snapshot_version
from ..common.definitions import COLLECTIONS

MARRIAGE = COLLECTIONS["MARRIAGE"]
CONSENT_VERSION = "unified-network-v1"
# The confirmation handler reserves keys inherited by JavaScript objects.
RESERVED_KEYS = {
    "__proto__", "constructor", "toLocaleString", "toString", "valueOf", "hasOwnProperty",
    "isPrototypeOf", "propertyIsEnumerable", "__defineGetter__", "__defineSetter__",
    "__lookupGetter__", "__lookupSetter__",
}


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


def confirmed_questions(questions):
    """Use only the metadata that the server transaction writes on explicit confirmation."""
    if not isinstance(questions, dict):
        raise ValueError("Invalid authoritative Q&A map")
    result = {}
    for key, row in questions.items():
        if not isinstance(row, dict) or row.get("source") not in ("profile", "voice"):
            continue
        confirmed = row.get("confirmedAt")
        if not isinstance(confirmed, datetime) or confirmed.tzinfo is None:
            continue
        if not isinstance(key, str) or key in RESERVED_KEYS or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", key):
            continue
        if type(row.get("layer")) is not int or not 1 <= row["layer"] <= 5:
            continue
        if not all(isinstance(row.get(name), str) and row[name].strip()
                   for name in ("answer", "question", "revision")):
            continue
        # The server validates the maximum in JavaScript UTF-16 code units.
        if len(row["answer"].encode("utf-16-le")) > 4000:
            continue
        if not re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", row["revision"], re.I):
            continue
        result[key] = {name: row[name] for name in (
            "question", "answer", "section", "layer", "clarificationTag", "createdAt",
            "updatedAt", "confirmedAt", "revision", "source",
        ) if name in row}
    return result


def read_network_source(db, user, transaction, relations, *, now=None):
    def read(name, key):
        return db.collection(name).document(key).get(transaction=transaction)

    qa_doc = read(MARRIAGE["QAS"], user)
    profile_doc = read(COLLECTIONS["USERS"]["USER_INFO"], user)
    exclusions = read("MATCH_EXCLUSIONS", user)
    conflicting_role = read(MARRIAGE["WALI_INFO"], user)
    identity_doc = read(MARRIAGE["IDENTITY_VERIFICATIONS"], user)
    profile = {**snapshot_data(profile_doc), "id": user} if profile_doc.exists else None
    identity = snapshot_data(identity_doc)
    qa_data = snapshot_data(qa_doc)
    if qa_doc.exists and qa_data.get("userId") != user:
        raise ValueError("Q&A owner mismatch")
    questions = confirmed_questions(qa_data.get("questions", {}))

    relation = verified_relationship(user, relations.limit(2).get(transaction=transaction))
    wali = snapshot_data(relation) if relation else {}
    wali_identity_doc = read(MARRIAGE["IDENTITY_VERIFICATIONS"], wali["waliId"]) if relation else None
    wali_identity = snapshot_data(wali_identity_doc) if wali_identity_doc else {}
    account_doc = read(MARRIAGE["WALI_INFO"], wali["waliId"]) if relation else None
    account = snapshot_data(account_doc) if account_doc else {}
    guardian_profile = read(COLLECTIONS["USERS"]["USER_INFO"], wali["waliId"]) if relation else None
    guardian_data = snapshot_data(guardian_profile) if guardian_profile else {}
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
        excluded = snapshot_data(exclusions).get("excluded", [])
        if not isinstance(excluded, list) or not all(isinstance(uid, str) for uid in excluded):
            raise ValueError("Invalid pair exclusions")
        profile["pairExclusions"] = excluded
        profile["age"], profile["ageUpperBound"] = bounds or (None, None)
    eligible = bool(
        network_opted_in(profile) and profile.get("userId") == user
        and is_profile_matchable(profile) and valid_preferences(profile)
        and bounds and guardian and account.get("waliId") == wali["waliId"]
        and is_profile_active(account) and not conflicting_role.exists
        and guardian_data.get("userId") == wali["waliId"] and is_profile_active(guardian_data)
    )
    # Time changes eligibility without a Firestore write. Fence both expiry
    # and the first possible birthday in claims, vector pointers and recovery.
    versions.append("age-v1:%d:%d:%d" % (
        bool(bounds), bool(bounds and bounds[0] != bounds[1]), bool(guardian)))
    versions.append(snapshot_version(account_doc) if account_doc else None)
    versions.append(snapshot_version(guardian_profile) if guardian_profile else None)
    versions.extend(["confirmed-v1", snapshot_version(exclusions)])
    return {
        "user": user, "versions": versions, "questions": questions, "profile": profile,
        "identity": {"status": "verified"} if bounds else {},
        "wali": wali, "eligible": eligible,
    }


def network_member(db, user, transaction=None):
    from google.cloud.firestore_v1.base_query import FieldFilter
    relations = (
        db.collection(MARRIAGE["USER_WALI_RELATION_VERIFICATIONS"])
        .where(filter=FieldFilter("userId", "==", user))
        .where(filter=FieldFilter("status", "==", "verified"))
    )
    return read_network_source(db, user, transaction, relations)


def current_member(db, user):
    """Take a single, consistent read for legacy transforms without their own transaction."""
    from google.cloud import firestore

    @firestore.transactional
    def read(tx):
        return network_member(db, user, tx)

    return read(db.transaction(read_only=True))


def eligible_pair(first, second):
    from .eligibility import is_candidate_hard_eligible
    if not first["eligible"] or not second["eligible"]:
        return False
    roles = (first["user"], second["user"], first["wali"].get("waliId"), second["wali"].get("waliId"))
    if not all(roles) or len(set(roles)) != 4:
        return False
    return is_candidate_hard_eligible(
        first["profile"], second["profile"], second["identity"], second["wali"])


def ranking_current(db, transaction, result):
    source = network_member(db, result["user_id"], transaction)
    if source["versions"] != result.get("participantVersions"):
        return False
    expected = result.get("candidateVersions", {})
    for row in result["matches"]:
        other = network_member(db, row["id"], transaction)
        if expected.get(row["id"]) != other["versions"] or not eligible_pair(source, other):
            return False
    return True
