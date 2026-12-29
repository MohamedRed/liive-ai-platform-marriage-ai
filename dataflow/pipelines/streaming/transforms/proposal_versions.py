"""Bind each proposed pair to the exact private evidence reviewed by the worker."""

import json
from hashlib import sha256


def member_stamp(user, versions):
    # The first nine entries identify Q&A, profile, participant proof,
    # relationship, wali proof, clock state and wali account. A separate exclusion of a
    # different pair must not revoke existing supervised introductions.
    encoded = json.dumps([user, versions[:9]], ensure_ascii=False, separators=(",", ":"))
    return sha256(encoded.encode()).hexdigest()


def stamp_proposals(rows, user, participant_versions, candidate_versions):
    participant = member_stamp(user, participant_versions)
    return [{
        **row,
        "participantStamp": participant,
        "candidateStamp": member_stamp(row["id"], candidate_versions[row["id"]]),
    } for row in rows]
