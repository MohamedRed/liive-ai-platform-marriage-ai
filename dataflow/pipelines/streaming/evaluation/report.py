"""Build a repeatable, aggregate report for the fictional offline exercises."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json

from . import calibration, discovery, experiment, knowledge, preference, relocation, uncertainty
from .cases import SPLITS, build_cases
from .preference_cases import samples as preferences
from .relocation_cases import samples
from .topics import LANGUAGES


def _digest(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return sha256(raw.encode()).hexdigest()


def _fixtures():
    """Fingerprint only built-in fictional material, including authored grades and revisions."""
    outputs = {}
    seen = set()
    for split in SPLITS:
        cases = build_cases(split)
        users = {person.uid for case in cases for person in (case.source, *case.pool)}
        if not users or seen & users:
            raise ValueError("Missing or repeated interview subjects across splits")
        seen.update(users)
        outputs[split] = {
            "interviews": _digest([asdict(case) for case in cases]),
            "preferences": _digest([asdict(case) for case in preferences(split)]),
            "relocation": _digest([{**asdict(case), "evidence": sorted(case.evidence)}
                                   for case in samples(split)]),
        }
    outputs["discovery"] = _digest({
        "scenes": discovery.SCENES,
        "proposals": [asdict(item) for item in discovery.CANDIDATES],
        "catalogue": [(item.digest, item.review) for item in knowledge.catalogue()],
    })
    return outputs


def _check_ranking(pool):
    if set(pool["arms"]) != set(experiment.ARMS) or not pool["case_count"]:
        raise ValueError("Incomplete ranking comparison")
    for arm in pool["arms"].values():
        scores = arm["metrics"]
        if set(scores) != {"forward", "reverse", "mutual"}:
            raise ValueError("Missing ranking direction")
        for score in scores.values():
            for key in ("retrieval_hard_violations", "ranking_hard_violations"):
                if type(score.get(key)) is not int or score[key] != 0:
                    raise ValueError("Missing or failed eligibility check")


def _check_preferences(results, size):
    if not size or set(results) != set(preference.ARMS):
        raise ValueError("Incomplete preference comparison")
    for row in results.values():
        groups = row["language"]
        if row["cases"] != size or set(groups) != set(LANGUAGES):
            raise ValueError("Missing preference cases")
        for metric, value in row.items():
            if metric != "language" and sum(group[metric] for group in groups.values()) != value:
                raise ValueError("Preference language counts disagree")


def _separate_timings(ranking, moves):
    if set(moves) != set(relocation.ARMS):
        raise ValueError("Incomplete relocation comparison")
    times = {
        "median_ms_per_pool": {key: arm.pop("median_ms_per_pool") for key, arm in ranking["arms"].items()},
        "relocation": {},
    }
    for key, arm in moves.items():
        if set(arm["language"]) != set(LANGUAGES):
            raise ValueError("Missing relocation language")
        times["relocation"][key] = {
            "elapsed_us": arm.pop("elapsed_us"),
            "uncached_us": arm.pop("uncached_us"),
            "elapsed_us_by_language": {lang: stats.pop("elapsed_us") for lang, stats in arm["language"].items()},
        }
    return times


def build(*, timings=False):
    ranking = experiment.run()
    moves = relocation.run()
    excerpts = preference.run()
    evidence = uncertainty.run()
    grades = calibration.run()
    suggestions = discovery.report(discovery.exercise())
    if (any(r["promotion_allowed"] is not False or r["provider_requests"] != 0 or r["reviewed"] is not False
            for r in (ranking, evidence, grades, excerpts)) or ranking["provider_cost_eur"] != 0
            or moves["provider_calls"] != 0 or moves["promotion_allowed"] is not False
            or any(row["provider_cost_eur"] != 0 or row["culturally_useful_unanimous"] is not None
                   for row in suggestions.values())):
        raise ValueError("Expected unreviewed offline exercises only")
    times = {}
    for split in SPLITS:
        _check_ranking(ranking[split])
        _check_preferences(excerpts[split], len(tuple(preferences(split))))
        directions = grades[split]["overall"]["directions"]
        arms = evidence[split]
        if (not directions or set(arms) != {"uniform_1", "priority_1", "uniform_2", "priority_2", "all"}
                or any(row["directions"] != directions for row in arms.values())):
            raise ValueError("Inconsistent directional populations")
        times[split] = _separate_timings(ranking[split], moves[split])
    result = {
        "schema": "jm-offline-evaluation-v1",
        "scope": "public_fictional_examples",
        "independently_reviewed": False, "promotion_allowed": False,
        "provider_requests": 0, "provider_cost_eur": 0,
        "fixture_sha256": _fixtures(),
        "ranking": ranking, "preferences": excerpts, "relocation": moves, "calibration": grades,
        "uncertainty": evidence, "discovery": suggestions,
    }
    if timings:
        result["local_timings"] = times
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--timings", action="store_true", help="Add local elapsed times to the JSON")
    mode.add_argument("--markdown", action="store_true", help="Print a concise summary")
    args = parser.parse_args()
    result = build(timings=args.timings)
    if args.markdown:
        from .report_summary import markdown
        print(markdown(result))
    else:
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
