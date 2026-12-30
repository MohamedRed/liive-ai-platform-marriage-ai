"""Mask optional answers in the authored benchmark. No ranking or training path."""

import json
from dataclasses import dataclass
from itertools import combinations
from statistics import mean

from .cases import build_cases
from .evidence import Reader, allowed, importance


@dataclass(frozen=True)
class Support:
    agreed: int
    resolved: int
    possible: int

    @property
    def agreement(self):
        return self.agreed / self.resolved if self.resolved else None

    @property
    def coverage(self):
        return self.resolved / self.possible if self.possible else None

    @property
    def bounds(self):
        """Unresolved preferences could all disagree or all agree. No distribution assumed."""
        if not self.possible:
            return None
        return (self.agreed / self.possible, (self.agreed + self.possible - self.resolved) / self.possible)


def optional_preferences(claims):
    return {topic: value for (role, topic), value in claims.items()
            if role == "partner" and value != "conflict" and importance(value)}


def support(wanted, actual, visible):
    resolved = agreed = 0
    for topic, value in wanted.items():
        if topic not in visible:
            continue
        claim = actual.get(("self", topic))
        if claim not in ("+", "-"):
            continue
        weight = importance(value)
        resolved += weight
        if (value in ("+", "y")) == (claim == "+"):
            agreed += weight
    return Support(agreed, resolved, sum(map(importance, wanted.values())))


def masks(wanted, budget, prioritized, skipped=()):
    """Average over all orders within ties. The selector never reads replies or grades."""
    if type(budget) is not int or budget not in (0, 1, 2):
        raise ValueError("Invalid optional topic budget")
    topics = sorted(set(wanted) - set(skipped))
    selections = list(combinations(topics, min(budget, len(topics))))
    if not prioritized:
        return selections

    def weight(selection):
        return sum(importance(wanted[topic]) for topic in selection)

    best = max(map(weight, selections))
    return [selection for selection in selections if weight(selection) == best]


def observations(cases):
    reader = Reader()
    for case in cases:
        for target in case.pool:
            permitted = allowed(case.source, target)
            if permitted == (target.uid in case.blocked):
                raise ValueError("Eligibility disagrees with fixture")
            if not permitted:
                continue
            left, right = reader.interpret(case.source.answers), reader.interpret(target.answers)
            for i, (owner, other) in enumerate(((left, right), (right, left))):
                grade = case.grades[target.uid][i]
                if type(grade) is not int or grade not in (0, 1, 2):
                    raise ValueError("Expected an ordinal directional grade")
                yield optional_preferences(owner), other, grade


def measure(rows, budget=None, prioritized=False):
    """Give each direction equal weight regardless of how many masks it allows."""
    coverage, scored, error, opposite, drift = [], [], [], [], []
    for wanted, actual, grade in rows:
        full = support(wanted, actual, wanted)
        if full.coverage is None or full.agreement is None:
            raise ValueError("Missing complete-context comparison")
        choices = [tuple(wanted)] if budget is None else masks(wanted, budget, prioritized)
        samples = [support(wanted, actual, visible) for visible in choices]
        estimates = [item.agreement for item in samples if item.agreement is not None]
        coverage.append(mean(item.coverage for item in samples))
        scored.append(len(estimates) / len(samples))
        error.append(sum(abs(value - grade / 2) for value in estimates) / len(samples))
        opposite.append(sum((grade == 0 and value == 1) or (grade == 2 and value == 0)
                            for value in estimates) / len(samples))
        drift.append(sum(abs(value - full.agreement) for value in estimates) / len(samples))

    def conditional(values):
        return sum(values) / sum(scored) if sum(scored) else None

    return {
        "directions": len(coverage),
        "mean_weight_resolved": mean(coverage),
        "abstention_share": 1 - mean(scored),
        "mean_absolute_grade_gap_when_scored": conditional(error),
        "opposite_extreme_share_when_scored": conditional(opposite),
        "mean_absolute_change_from_full_when_scored": conditional(drift),
    }


def run():
    report = {"version": 1, "label_kind": "synthetic_ordinal", "reviewed": False,
              "promotion_allowed": False, "provider_requests": 0}
    for split in ("development", "holdout"):
        rows = list(observations(build_cases(split)))
        arms = {"all": measure(rows)}
        for budget in (1, 2):
            for name in ("uniform", "priority"):
                arms[f"{name}_{budget}"] = measure(rows, budget, name == "priority")
        report[split] = arms
    return report


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, allow_nan=False))
