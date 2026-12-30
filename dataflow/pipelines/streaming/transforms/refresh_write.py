"""Ordering guards for final writes from bounded matching refreshes.

A window is an ordering token, not proof that every answer edit or external
evidence write was processed. Single-final-pane semantics are assumed.
"""

from __future__ import annotations

from collections.abc import Mapping

REFRESH_WINDOW_FIELD = "refreshWindowEndMicros"


def _valid_window(value):
    return type(value) is int and value > 0


def is_newer_refresh(existing: Mapping, incoming_window):
    """Allow legacy writes until the first versioned write; then fail closed."""
    if REFRESH_WINDOW_FIELD not in existing:
        return incoming_window is None or _valid_window(incoming_window)
    previous = existing[REFRESH_WINDOW_FIELD]
    return _valid_window(previous) and _valid_window(incoming_window) and incoming_window > previous


def commit_refresh_document(
    db, doc_ref, payload, incoming_window, *,
    accept=None, fingerprint_field=None, current=None,
):
    """Atomically compare and write; return True only for a changed document.

    A newer refresh with identical match fingerprint advances the ordering
    token without releasing duplicate notification/scheduling actions.
    The optional acceptance predicate must be deterministic and side-effect free.
    """
    from google.cloud import firestore

    @firestore.transactional
    def apply(transaction):
        snapshot = doc_ref.get(transaction=transaction)
        existing = (snapshot.to_dict() or {}) if snapshot.exists else {}
        if current is not None and not current(transaction):
            return False
        if not is_newer_refresh(existing, incoming_window):
            return False
        if (
            fingerprint_field
            and payload.get(fingerprint_field)
            and existing.get(fingerprint_field) == payload[fingerprint_field]
        ):
            if incoming_window is not None:
                transaction.set(doc_ref, {REFRESH_WINDOW_FIELD: incoming_window}, merge=True)
            return False
        if accept is not None and not accept(existing):
            return False
        update = dict(payload)
        if incoming_window is not None:
            update[REFRESH_WINDOW_FIELD] = incoming_window
        transaction.set(doc_ref, update, merge=True)
        return True

    return apply(db.transaction())
