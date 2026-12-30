"""Independent grading of the built-in preference excerpts, without showing proposed labels."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
from uuid import uuid4

from .cases import SPLITS, opaque_id
from .interview_turns import current
from .preference import ARMS, LABELS, measure
from .preference_cases import samples
from .review_forms import evidence_ratings, read_reviews
from .topics import LANGUAGES


def _cases(language):
    if language not in LANGUAGES:
        raise ValueError("Unknown language")
    cases = {}
    for split in SPLITS:
        for case in samples(split):
            if case.language != language:
                continue
            visible = replace(case, turns=current(case.turns))
            code = opaque_id(json.dumps([case.question, [row.text for row in visible.turns]]))
            if code in cases:
                raise ValueError("Repeated excerpt")
            cases[code] = (split, visible)
    if {group for group, _ in cases.values()} != set(SPLITS):
        raise ValueError("Missing split")
    return dict(sorted(cases.items()))


def _form(language, cases):
    return {
        "schema": "jm-preference-review-v1", "edition": 1, "scope": language,
        "copy": uuid4().hex, "reviewed_on": None,
        "items": {code: {
            "question": case.question,
            "answers": [{"number": str(i), "text": row.text} for i, row in enumerate(case.turns, 1)],
            "ratings": {"decision": None, "evidence": [], "wording_clear": None},
        } for code, (_, case) in cases.items()},
    }


def packet(language):
    return _form(language, _cases(language))


def _ratings(item, values):
    return evidence_ratings(item, values, (*LABELS, "unsure"))


def compare(language, sheets, *, today=None):
    cases = _cases(language)
    votes = read_reviews(_form(language, cases), sheets, _ratings, today=today)
    result = {"language": language, "copies": len(votes), "provider_calls": 0, "promotion_allowed": False}
    for split in SPLITS:
        agreed, changed, disputes = [], [], {}
        for code, (group, case) in cases.items():
            if split != group:
                continue
            ratings = [sheet[code] for sheet in votes]
            decisions = {row["decision"] for row in ratings}
            issues = []
            if len(decisions) != 1 or "unsure" in decisions:
                issues.append("decision")
            if len({row["evidence"] for row in ratings}) != 1:
                issues.append("evidence")
            if not all(row["wording_clear"] for row in ratings):
                issues.append("wording_clear")
            if issues:
                disputes[code] = issues
                continue
            label = ratings[0]["decision"]
            if case.label != label:
                changed.append(code)
            agreed.append(replace(case, label=label))
        result[split] = {
            "cases": len(agreed) + len(disputes), "unresolved": disputes,
            "consensus_changes": changed,
            "scores": None if disputes else {arm: measure(agreed, arm) for arm in ARMS},
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("language", choices=LANGUAGES)
    parser.add_argument("sheets", nargs="*", type=Path)
    args = parser.parse_args()
    try:
        if args.sheets:
            result = compare(args.language, (path.read_bytes() for path in args.sheets))
        else:
            result = packet(args.language)
    except (ValueError, OSError, RecursionError):
        parser.error("Use two or more distinct current copies with dates, decisions, evidence and wording ratings.")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
