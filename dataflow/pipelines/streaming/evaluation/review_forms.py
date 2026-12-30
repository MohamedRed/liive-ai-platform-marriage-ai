"""Validation shared by the fictional interview and editorial review tools."""
import argparse
from datetime import date
from pathlib import Path
import json
import re


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field")
        result[key] = value
    return result


def _check(raw, reference, seen, today, validate):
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
        if not isinstance(values, dict) or values.keys() != expected["ratings"].keys():
            raise ValueError("Missing decision")
        if item != {name: value for name, value in expected.items() if name != "ratings"}:
            raise ValueError("Changed source, scene or wording")
        result[key] = validate(expected, values)
    return result


def read_reviews(reference, sheets, validate, *, today=None):
    """Match exact content and validate each rating. Copy IDs cannot establish independence."""
    reference = json.loads(json.dumps(reference))
    as_of = today or date.today()
    seen = set()
    reviews = [_check(raw, reference, seen, as_of, validate) for raw in sheets]
    if len(reviews) < 2:
        raise ValueError("Two separately issued sheets are required")
    return reviews


def evidence_ratings(item, values, choices):
    if values["decision"] not in choices or type(values["wording_clear"]) is not bool:
        raise ValueError("Missing decision or wording assessment")
    evidence = values["evidence"]
    numbers = {row["number"] for row in item["answers"]}
    if (not isinstance(evidence, list) or not evidence
            or not all(isinstance(n, str) and n in numbers for n in evidence)
            or len(set(evidence)) != len(evidence)):
        raise ValueError("Cite distinct current answers by number")
    return {**values, "evidence": frozenset(int(n) - 1 for n in evidence)}


def review_cli(description, scopes, packet, compare):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("scope", choices=scopes)
    parser.add_argument("sheets", nargs="*", type=Path)
    parser.add_argument("--html", action="store_true", help="Issue a new blank offline review form")
    args = parser.parse_args()
    if args.html and args.sheets:
        parser.error("Use --html only to issue a blank copy.")
    try:
        if args.html:
            from .ranking_form import render
            print(render(packet(args.scope)))
            return
        result = compare(args.scope, (path.read_bytes() for path in args.sheets)) if args.sheets else packet(args.scope)
    except (ValueError, OSError, RecursionError):
        parser.error("Use two or more distinct, complete, current review packets with dates and ratings.")
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
