"""Print offline review packets or compare completed copies against the exact current edition."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
from uuid import uuid4

from .discovery import exercise, report, review_sheet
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


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field")
        result[key] = value
    return result


def _check(raw, reference, seen, today):
    if len(raw) > 512_000:
        raise ValueError("Oversized sheet")
    data = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(data, dict) or data.keys() != reference.keys():
        raise ValueError("Unexpected sheet")
    for field in ("schema", "edition", "scope"):
        if type(data[field]) is not type(reference[field]) or data[field] != reference[field]:
            raise ValueError("Different review edition or scope")
    code = data["copy"]
    if not isinstance(code, str) or not re.fullmatch("[a-f0-9]{32}", code) or code in seen:
        raise ValueError("Missing or repeated review copy")
    seen.add(code)
    when = data["reviewed_on"]
    if (not isinstance(when, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when)
            or date.fromisoformat(when) > today):
        raise ValueError("Invalid date")
    items = data["items"]
    if not isinstance(items, dict) or items.keys() != reference["items"].keys():
        raise ValueError("Stale or incomplete item set")
    result = {}
    for key, item in items.items():
        if not isinstance(item, dict):
            raise ValueError("Invalid item")
        values = item.pop("ratings", None)
        expected = reference["items"][key]
        if (not isinstance(values, dict) or values.keys() != expected["ratings"].keys()
                or any(type(value) is not bool for value in values.values())):
            raise ValueError("Missing decision")
        if item != {name: value for name, value in expected.items() if name != "ratings"}:
            raise ValueError("Changed source, scene or wording")
        result[key] = values
    return result


def compare(scope, sheets, *, today=None):
    """Report disagreements and objections. Copy IDs cannot establish reviewer independence."""
    reference = json.loads(json.dumps(packet(scope)))
    seen = set()
    reviews = [_check(raw, reference, seen, today or date.today()) for raw in sheets]
    if len(reviews) < 2:
        raise ValueError("Two separately issued sheets are required")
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
