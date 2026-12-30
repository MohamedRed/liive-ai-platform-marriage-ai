"""Print offline review packets or compare completed copies against the exact current edition."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

from .discovery import exercise, report, review_sheet
from .review_forms import read_reviews
from .knowledge import LANGUAGES, VERSION, catalogue

CRITERIA = ("source_fit", "wording", "cultural_fit", "safety", "voluntary", "follow_up")
DISCOVERY = "discovery"


def packet(scope):
    if scope == DISCOVERY:
        items = review_sheet(exercise())
        criteria = ("useful", "safe")
    elif scope in LANGUAGES:
        items = {
            entry.id: {
                "digest": entry.digest,
                "source": entry.title,
                "url": entry.url,
                "scope": entry.scope,
                "rationale": entry.rationale,
                "sensitivity": entry.sensitivity,
                "question": entry.question(scope),
                "follow_up": entry.question(scope, True),
            }
            for entry in catalogue() if entry.review == "proposed"
        }
        criteria = CRITERIA
    else:
        raise ValueError("Unsupported review scope")
    if not items:
        raise ValueError("No current proposals")
    return {
        "schema": "jm-review-v1", "edition": VERSION, "scope": scope, "copy": uuid4().hex,
        "reviewed_on": None,
        "items": {key: {**view, "ratings": dict.fromkeys(criteria)} for key, view in items.items()},
    }


def _ratings(_item, values):
    if any(type(value) is not bool for value in values.values()):
        raise ValueError("Missing decision")
    return values


def compare(scope, sheets, *, today=None):
    """Report disagreements and objections. Copy IDs cannot establish reviewer independence."""
    reference = packet(scope)
    reviews = read_reviews(reference, sheets, _ratings, today=today)
    concerns, differences = {}, {}
    for key, item in reference["items"].items():
        for field in item["ratings"]:
            decisions = {review[key][field] for review in reviews}
            if False in decisions:
                concerns.setdefault(key, []).append(field)
            if len(decisions) > 1:
                differences.setdefault(key, []).append(field)
    summary = {
        "scope": scope, "copies": len(reviews), "items": len(reference["items"]),
        "concerns": concerns, "disagreements": differences, "delivery_authorized": False,
    }
    if scope == DISCOVERY:
        votes = [{key: row["useful"] for key, row in review.items()} for review in reviews]
        summary["comparison"] = report(exercise(), reviews=votes)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=(*LANGUAGES, DISCOVERY))
    parser.add_argument("sheets", nargs="*", type=Path)
    args = parser.parse_args()
    try:
        if args.sheets:
            result = compare(args.scope, (path.read_bytes() for path in args.sheets))
        else:
            result = packet(args.scope)
    except (ValueError, OSError, RecursionError):
        parser.error("Use two or more distinct, complete, current review packets with boolean ratings and dates.")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
