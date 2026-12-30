"""Confirmed answers in the offline, fictional interview exercises."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Turn:
    key: str
    revision: int
    text: str


def current(turns):
    """Collapse retries and edits before applying any context budget."""
    revisions = {}
    latest = {}
    for turn in turns:
        if type(turn.revision) is not int or turn.revision < 1 or not turn.text.strip() or not turn.key:
            raise ValueError("Invalid fictional revision")
        if revisions.setdefault((turn.key, turn.revision), turn.text) != turn.text:
            raise ValueError("Conflicting copies of a revision")
        if turn.key not in latest or turn.revision > latest[turn.key].revision:
            latest[turn.key] = turn
    return tuple(latest.values())
