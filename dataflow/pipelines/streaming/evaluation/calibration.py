"""Compare directional judgments about fictional interviews, never relationship outcomes."""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
import json
from statistics import mean

from .cases import build_cases
from .uncertainty import observations, support


@dataclass(frozen=True)
class Assessment:
    agreement: Fraction | None
    coverage: float | None
    grade: int

    def __post_init__(self):
        if type(self.grade) is not int or self.grade not in (0, 1, 2):
            raise ValueError("Invalid relevance judgment")
        if self.coverage is not None and (type(self.coverage) not in (int, float) or not 0 <= self.coverage <= 1):
            raise ValueError("Invalid evidence coverage")
        if self.coverage:
            if not isinstance(self.agreement, Fraction) or not 0 <= self.agreement <= 1:
                raise ValueError("Invalid agreement")
        elif self.agreement is not None:
            raise ValueError("No agreement without evidence")


def assessments(cases):
    for wanted, actual, grade in observations(cases):
        evidence = support(wanted, actual, wanted)
        level = Fraction(evidence.agreed, evidence.resolved) if evidence.resolved else None
        yield Assessment(level, evidence.coverage, grade)


def _rates(rows):
    if not rows:
        raise ValueError("Missing supported development judgments")
    return tuple(mean(row.grade >= threshold for row in rows) for threshold in (1, 2))


def _groups(rows):
    groups = defaultdict(list)
    for row in rows:
        if row.agreement is not None:
            groups[row.agreement].append(row)
    return groups


def _loss(rates, grade):
    # Normalized ranked probability score for three ordered grades.
    return mean((probability - (grade >= threshold)) ** 2 for threshold, probability in enumerate(rates, 1))


def _scores(rows, table, constant):
    supported = [row for row in rows if row.agreement in table]
    return {
        "directions": len(rows),
        "no_agreement_evidence": sum(row.agreement is None for row in rows),
        "unseen_agreement": sum(row.agreement is not None and row.agreement not in table for row in rows),
        "compared": len(supported),
        "constant_loss": mean(_loss(constant, row.grade) for row in supported) if supported else None,
        "agreement_loss": mean(_loss(table[row.agreement], row.grade) for row in supported) if supported else None,
    }


def compare(development, holdout):
    """Use only the exact levels and rates seen in development. Never fill unsupported levels."""
    if not development or not holdout:
        raise ValueError("Both splits are required")
    dev = _groups(development)
    constant = _rates([row for rows in dev.values() for row in rows])
    table = {level: _rates(rows) for level, rows in dev.items()}
    result = {"rate_order": ["plausible_or_strong", "strong"], "constant_rates": constant}
    for split, rows in (("development", development), ("holdout", holdout)):
        groups = _groups(rows)
        result[split] = {
            "overall": _scores(rows, table, constant),
            "complete_evidence": _scores([r for r in rows if r.coverage == 1], table, constant),
            "partial_evidence": _scores([r for r in rows if r.coverage is not None and r.coverage < 1],
                                        table, constant),
            "no_preferences": sum(row.coverage is None for row in rows),
            "levels": {
                str(level): {
                    "directions": len(group),
                    "mean_weight_resolved": mean(r.coverage for r in group),
                    "development_rates": table.get(level),
                    "observed_rates": _rates(group),
                } for level, group in sorted(groups.items())
            },
        }
    return result


def evaluate(development, holdout):
    def people(cases):
        return {person.uid for case in cases for person in (case.source, *case.pool)}

    if people(development) & people(holdout):
        raise ValueError("Overlapping participants across splits")
    return compare(list(assessments(development)), list(assessments(holdout)))


def run():
    return {
        "version": 1, "label_kind": "fictional_directional_grades", "reviewed": False,
        "provider_requests": 0, "promotion_allowed": False,
        **evaluate(build_cases("development"), build_cases("holdout")),
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, allow_nan=False))
