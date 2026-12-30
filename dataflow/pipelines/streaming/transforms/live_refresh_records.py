"""Firestore snapshot and lease helpers shared by refresh transactions."""
from datetime import datetime, timezone

ACTIVE = "MATCHING_REFRESH_ACTIVE"
VECTOR_LEDGER = "MATCHING_REFRESH_VECTOR_LEDGER"
LEASE_SECONDS = 300


class SupersededRefresh(RuntimeError):
    """The source or candidate version changed; rebuild from current state."""


def utcnow():
    return datetime.now(timezone.utc)


def snapshot_version(snapshot):
    return snapshot.update_time.isoformat() if snapshot.exists else None


def snapshot_data(snapshot):
    return (snapshot.to_dict() or {}) if snapshot.exists else {}


def owns_attempt(queue, claim, now):
    return (
        queue.get("pending") is True
        and queue.get("requestId") == claim["request_id"]
        and queue.get("attemptId") == claim["attempt_id"]
        and queue.get("leaseUntil") is not None
        and queue["leaseUntil"] > now
    )
