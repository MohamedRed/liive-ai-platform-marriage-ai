"""Check the same two participant and two wali revisions as the decision service."""
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256


class MatchVideoAuthorizationError(ValueError):
    def __init__(self):
        super().__init__("Supervised introduction unavailable.")


def require(condition):
    if not condition:
        raise MatchVideoAuthorizationError()


def verified_contact(claims):
    """Match the email and phone session claims used by the introduction handlers."""
    if not isinstance(claims, dict) or not isinstance(claims.get("firebase", {}), dict):
        return False
    provider = claims.get("firebase", {}).get("sign_in_provider")
    if provider == "anonymous":
        return False
    phone = claims.get("phone_number")
    return claims.get("email_verified") is True or (
        provider == "phone" and isinstance(phone, str) and re.fullmatch(r"\+[1-9][0-9]{7,14}", phone) is not None
    )


def parse_supervised_video_request(data):
    require(isinstance(data, dict) and set(data) == {"revision"})
    revision = data["revision"]
    require(isinstance(revision, str) and re.fullmatch(r"[a-f0-9]{64}", revision))
    return revision


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return sha256(encoded.encode()).hexdigest()


def identifier(value):
    return (isinstance(value, str) and 0 < len(value) <= 128 and "/" not in value
            and value not in (".", "..") and value == value.strip())


def approval_roles(record, revision):
    require(isinstance(record, dict) and record.get("revision") == revision and not record.get("closed"))
    members, walis = record.get("members"), record.get("walis")
    for roles, consent in ((members, record.get("acceptedBy")), (walis, record.get("approvedBy"))):
        require(isinstance(roles, list) and len(roles) == 2 and all(map(identifier, roles)))
        require(isinstance(consent, list) and len(consent) == 2 and all(map(identifier, consent)))
        require(roles == sorted(consent))
    notify = record.get("notify")
    require(isinstance(notify, list) and all(map(identifier, notify)))
    require(len(set(notify)) == len(notify) and set(notify) <= set(members))
    require(len(set(members + walis)) == 4)
    return tuple(members + walis)


def current_day(proof, now):
    require(isinstance(proof, dict) and isinstance(proof.get("ageProof"), dict))
    checked = proof["ageProof"].get("checkedAt")
    require(isinstance(checked, datetime) and checked.tzinfo and checked <= now)
    days = (now.date() - checked.astimezone(timezone.utc).date()).days
    require(days < 365)
    return int(days > 0)


def member_stamp(user, other, relation, documents, now):
    """All other eligibility inputs must have exactly the versions the worker saw."""
    wali = relation.to_dict()["waliId"]
    require(relation.id == user + "_" + wali)

    def doc(collection, uid):
        return documents.get((collection, uid))

    def version(collection, uid):
        snapshot = doc(collection, uid)
        return snapshot.update_time.isoformat() if snapshot is not None else None

    def owned(collection, uid, field="userId"):
        snapshot = doc(collection, uid)
        require(snapshot is not None)
        data = snapshot.to_dict()
        require(isinstance(data, dict) and data.get(field) == uid)
        return data

    def proof(uid, role):
        data = owned("ID_VERIFICATIONS", uid, role)
        require(not ("userId" in data and "waliId" in data))
        return current_day(data, now)

    require(doc("WALI_INFO", user) is None)
    exclusions = doc("MATCH_EXCLUSIONS", user)
    if exclusions is not None:
        blocked = exclusions.to_dict().get("excluded")
        require(isinstance(blocked, list) and all(map(identifier, blocked)) and other not in blocked)
    owned("QAS", user)
    owned("USER_INFO", user)
    owned("USER_INFO", wali)
    owned("WALI_INFO", wali, "waliId")
    day = proof(user, "userId")
    proof(wali, "waliId")
    versions = [
        version("QAS", user), version("USER_INFO", user), version("ID_VERIFICATIONS", user),
        sha256(relation.id.encode()).hexdigest(), relation.update_time.isoformat(),
        version("ID_VERIFICATIONS", wali), f"age-v1:1:{day}:1", version("WALI_INFO", wali),
        version("USER_INFO", wali), "confirmed-v1",
    ]
    require(all(versions))
    return digest([user, versions])


@dataclass(frozen=True)
class Access:
    slot: int
    revision: str

    @property
    def room(self):
        return room_name(self.revision, self.slot)


def room_name(revision, slot):
    require(slot in range(4))
    return "jm-supervised-" + digest([revision, slot])


def authorize_supervised_video_room(db, revision, caller):
    from google.cloud import firestore
    from google.cloud.firestore_v1.base_query import FieldFilter

    parse_supervised_video_request({"revision": revision})

    @firestore.transactional
    def check(tx):
        records = db.collection("MATCH_DECISIONS").where(
            filter=FieldFilter("revision", "==", revision)).limit(2).get(transaction=tx)
        require(len(records) == 1)
        roles = approval_roles(records[0].to_dict(), revision)
        require(records[0].id == digest(roles[:2]))
        if caller is not None:
            require(identifier(caller) and caller in roles)

        relationships = []
        keys = set()
        for uid in roles[:2]:
            links = (db.collection("USER_WALI_RELATION_VERIFICATIONS")
                     .where(filter=FieldFilter("userId", "==", uid))
                     .where(filter=FieldFilter("status", "==", "verified")).limit(2).get(transaction=tx))
            require(len(links) == 1 and links[0].to_dict().get("waliId") in roles[2:])
            relationships.append(links[0])
            keys.update((name, uid) for name in ("QAS", "MATCH_EXCLUSIONS"))
        require({link.to_dict()["waliId"] for link in relationships} == set(roles[2:]))
        keys.update((name, uid) for uid in roles for name in ("WALI_INFO", "USER_INFO", "ID_VERIFICATIONS"))
        refs = [db.collection(name).document(uid) for name, uid in keys]
        # Check ownership without reading interview content or contact details.
        fields = ["userId", "waliId", "ageProof.checkedAt", "excluded"]
        docs = db.get_all(refs, field_paths=fields, transaction=tx)
        snapshots = {(doc.reference.parent.id, doc.id): doc for doc in docs if doc is not None and doc.exists}
        now = datetime.now(timezone.utc)
        stamps = [member_stamp(roles[i], roles[1-i], link, snapshots, now)
                  for i, link in enumerate(relationships)]
        require(digest(sorted(stamps)) == revision)
        return Access(roles.index(caller) if caller is not None else -1, revision)

    return check(db.transaction(read_only=True))
