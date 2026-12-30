"""Blind review of fictional relocation answers. No participant or production inputs."""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

from .relocation import ARMS, current, measure
from .relocation_cases import samples
from .review_forms import read_reviews

QUESTIONS = {
    "en": "Has the speaker clearly said they can move from Uppsala to Stockholm?",
    "sv": "Har personen tydligt sagt att hen kan flytta från Uppsala till Stockholm?",
    "fr": "La personne a-t-elle clairement dit qu’elle pouvait déménager d’Uppsala à Stockholm ?",
    "ar": "هل أوضح المتحدث أنه يستطيع الانتقال من أوبسالا إلى ستوكهولم؟",
}
SPLITS = ("development", "holdout")


def _cases(language):
    if language not in QUESTIONS:
        raise ValueError("Unknown language")
    cases = {}
    for split in SPLITS:
        for case in samples(split):
            if case.language != language:
                continue
            rows = current(case.turns)
            # Codes and presentation order depend only on the visible text.
            text = json.dumps([QUESTIONS[language], [row.text for row in rows]], ensure_ascii=False)
            code = sha256(text.encode()).hexdigest()[:16]
            if code in cases:
                raise ValueError("Duplicate fictional interview")
            cases[code] = (split, case, rows)
    if {split for split, _, _ in cases.values()} != set(SPLITS):
        raise ValueError("Missing split")
    return dict(sorted(cases.items()))


def _form(language, cases):
    return {
        "schema": "jm-relocation-review-v1", "edition": 1, "scope": language,
        "copy": uuid4().hex, "reviewed_on": None,
        "items": {code: {
            "question": QUESTIONS[language],
            "answers": [{"number": str(i), "text": row.text} for i, row in enumerate(rows, 1)],
            "ratings": {"decision": None, "evidence": [], "wording_clear": None},
        } for code, (_, _, rows) in cases.items()},
    }


def packet(language):
    return _form(language, _cases(language))


def _ratings(item, values):
    decision, evidence = values["decision"], values["evidence"]
    if decision not in ("yes", "no", "ask") or type(values["wording_clear"]) is not bool:
        raise ValueError("Missing decision or wording assessment")
    numbers = {row["number"] for row in item["answers"]}
    if (not isinstance(evidence, list) or not evidence
            or not all(isinstance(n, str) and n in numbers for n in evidence)
            or len(set(evidence)) != len(evidence)):
        raise ValueError("Cite distinct current answers by number")
    return {**values, "evidence": frozenset(int(n) - 1 for n in evidence)}


def _metrics(cases):
    scores = {}
    for arm in ARMS:
        counts, _ = measure(cases, arm)
        scores[arm] = {key: counts[key] for key in (
            "cases", "correct_decisions", "false_willing", "questions", "needs_question",
            "clarifications_on_ambiguous", "informed_clarifications", "complete_contexts",
        )}
    return scores


def compare(language, sheets, *, today=None):
    """Report each conflict. Never select only the easy cases from a disputed split."""
    cases = _cases(language)
    reviews = read_reviews(_form(language, cases), sheets, _ratings, today=today)
    result = {
        "language": language, "copies": len(reviews), "provider_calls": 0, "promotion_allowed": False,
    }
    for split in SPLITS:
        confirmed = []
        unresolved, differences = {}, {}
        for code, (group, case, rows) in cases.items():
            if group != split:
                continue
            votes = [review[code] for review in reviews]
            issues = [field for field in ("decision", "evidence")
                      if len({vote[field] for vote in votes}) > 1]
            if any(not vote["wording_clear"] for vote in votes):
                issues.append("wording_clear")
            authored = {"decision": case.label,
                        "evidence": frozenset(i for i, row in enumerate(rows) if row.key in case.evidence)}
            changed = [key for key, value in authored.items() if any(v[key] != value for v in votes)]
            if changed:
                differences[code] = changed
            if issues:
                unresolved[code] = issues
                continue
            keys = frozenset(rows[i].key for i in votes[0]["evidence"])
            confirmed.append(replace(case, label=votes[0]["decision"], evidence=keys))
        result[split] = {
            "cases": len(confirmed) + len(unresolved), "unresolved": unresolved,
            "differences_from_author": differences,
            "scores": None if unresolved else _metrics(confirmed),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("language", choices=tuple(QUESTIONS))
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
