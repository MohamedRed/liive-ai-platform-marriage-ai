"""Prepare or compare blind grades for complete fictional candidate pools."""
import argparse
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

from . import calibration
from .cases import Case, build_cases
from .evidence import allowed
from .experiment import ARMS, measure
from .review_forms import read_reviews
from .topics import LANGUAGES

DIRECTIONS = ("forward", "reverse", "mutual")
SCOPES = (*LANGUAGES, *(lang + "-mixed" for lang in LANGUAGES))
SPLITS = ("development", "holdout")


def _code(text):
    return sha256(json.dumps(text, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def _view(person):
    return [{"language": row.language, "question": row.question, "answer": row.answer}
            for row in person.answers.values()]


@dataclass(frozen=True)
class Pool:
    case: Case
    code: str
    item: dict
    ids: dict[str, str]


def _pool(case):
    source = _view(case.source)
    candidates, ids = {}, {}
    for peer in case.pool:
        eligible = allowed(case.source, peer)
        if eligible == (peer.uid in case.blocked):
            raise ValueError("Eligibility disagrees with fixture")
        if not eligible:
            continue
        view = _view(peer)
        code = _code([source, view])
        if code in ids:
            raise ValueError("Duplicated candidate interview")
        ids[code] = peer.uid
        candidates[code] = view
    if not ids or len(set(ids.values())) != len(ids):
        raise ValueError("Missing or repeated candidate")
    # Presentation order is independent of the author grades, retrieval and ranking.
    item = {"source": source, "candidates": dict(sorted(candidates.items()))}
    code = _code(item)
    item["ratings"] = {key: dict.fromkeys((*DIRECTIONS, "wording_clear")) for key in sorted(ids)}
    return Pool(case, code, item, ids)


def _pools(scope):
    if scope not in SCOPES:
        raise ValueError("Unknown language scope")
    language = scope.split("-")[0]
    pairing = "mixed" if scope.endswith("-mixed") else "same"
    pools = {}
    for split in SPLITS:
        case, = [c for c in build_cases(split) if c.language_pair == pairing
                 and next(iter(c.source.answers.values())).language == language]
        pools[split] = _pool(case)
    if len({pool.code for pool in pools.values()}) != len(SPLITS):
        raise ValueError("Repeated interview pool")
    return pools


def _form(scope, pools):
    return {
        "schema": "jm-ranking-review-v1", "edition": 1, "scope": scope, "copy": uuid4().hex,
        "reviewed_on": None,
        "items": dict(sorted((pool.code, pool.item) for pool in pools.values())),
    }


def packet(scope):
    return _form(scope, _pools(scope))


def _validate(_item, ratings):
    for vote in ratings.values():
        if not isinstance(vote, dict) or set(vote) != {*DIRECTIONS, "wording_clear"}:
            raise ValueError("Missing judgment")
        if type(vote["wording_clear"]) is not bool:
            raise ValueError("Missing wording judgment")
        for field in DIRECTIONS:
            grade = vote[field]
            if grade != "unsure" and (type(grade) is not int or grade not in (0, 1, 2)):
                raise ValueError("Invalid directional judgment")
    return ratings


def _consensus(pool, reviews):
    grades = {uid: (0, 0, 0) for uid in pool.case.blocked}
    issues, changes = {}, {}
    for code, uid in sorted(pool.ids.items()):
        votes = [review[pool.code][code] for review in reviews]
        disputed = [key for key in DIRECTIONS if any(
            row[key] == "unsure" or row[key] != votes[0][key] for row in votes)]
        if any(not row["wording_clear"] for row in votes):
            disputed.append("wording_clear")
        if disputed:
            issues[code] = disputed
        else:
            grades[uid] = tuple(votes[0][key] for key in DIRECTIONS)
        differing = [key for i, key in enumerate(DIRECTIONS)
                     if any(v[key] != "unsure" and v[key] != pool.case.grades[uid][i] for v in votes)]
        if differing:
            changes[code] = differing
    # Never discard individual disputes to produce a more favorable comparison.
    case = scores = None
    if not issues:
        case = replace(pool.case, grades=grades)
        scores = {arm: measure([case], arm)[0]["metrics"] for arm in ARMS}
    return case, {
        "pool": pool.code, "eligible": len(pool.ids), "excluded": len(pool.case.blocked),
        "unresolved": issues, "differences_from_author": changes, "scores": scores,
    }


def compare(scope, sheets, *, today=None):
    pools = _pools(scope)
    reviews = read_reviews(_form(scope, pools), sheets, _validate, today=today)
    result = {
        "scope": scope, "copies": len(reviews), "provider_requests": 0, "promotion_allowed": False,
        "k": 2, "calibration": None,
    }
    resolved = {}
    for split, pool in pools.items():
        resolved[split], result[split] = _consensus(pool, reviews)
    if all(resolved.values()):
        result["calibration"] = calibration.evaluate([resolved["development"]], [resolved["holdout"]])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=SCOPES)
    parser.add_argument("sheets", nargs="*", type=Path)
    parser.add_argument("--html", action="store_true", help="Print one new offline form instead of JSON")
    args = parser.parse_args()
    if args.html and args.sheets:
        parser.error("Use --html only to issue a blank copy.")
    try:
        if args.html:
            from .ranking_form import render
            print(render(packet(args.scope)))
            return
        if args.sheets:
            result = compare(args.scope, (path.read_bytes() for path in args.sheets))
        else:
            result = packet(args.scope)
    except (ValueError, OSError, RecursionError):
        parser.error("Use two or more distinct current copies with complete grades and wording assessments.")
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
