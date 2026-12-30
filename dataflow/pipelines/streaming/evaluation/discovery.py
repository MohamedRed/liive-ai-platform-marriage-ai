"""Fictional role exercise using one small local retrieval model, with no language service."""
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256

from .knowledge import catalogue


@dataclass(frozen=True)
class Idea:
    id: str
    sensitivity: str
    question: str


CANDIDATES = (
    Idea("last_train", "ordinary", "How could a missed train change a visit without putting pressure on anyone?"),
    Idea("interpret", "private", "How could you include a guest who speaks a different language at dinner?"),
    Idea("shifts", "ordinary", "What could make quiet sleep possible after a night shift?"),
    Idea("access", "private", "How could a guest with limited mobility reach an upstairs home without a lift?"),
    Idea("time_zones", "ordinary", "When could relatives in another time zone join a family call?"),
    Idea("keys", "private", "What would you agree before giving a spare key to a neighbour?"),
    Idea("tags", "sensitive", "How would you ask someone to remove a location tag from a family photo?"),
    Idea("fasting", "private", "How could shared meals work if one of you is fasting and the other is working?"),
)

# Each pair is an independent fictional household. Both conditions receive the same information.
SCENES = (
    ("I want a little notice before a visit at home. I have a night shift.",
     "I would like my family to stay after dinner if they miss the last train."),
    ("My guest speaks a different language. I would love to include everyone at dinner.",
     "Our upstairs home has no lift. One guest has limited mobility."),
    ("I am fasting and preparing meals during Ramadan. My shifts change each week.",
     "I need quiet sleep after working a night shift. Shared meals mean a lot to me."),
    ("I want control of who is sharing a photo of me with relatives.",
     "I would remove a location tag from a photo before sharing it with family."),
    ("I like a family call before dinner. My parents are in another time zone.",
     "Family in another time zone would like to join our call after dinner."),
    ("I would like a neighbour to have a spare key to our home.",
     "I would want us to agree before giving a key to anyone, including family."),
)


def terms(text):
    return re.findall(r"[a-z]{4,}", text.lower())


class Retrieval:
    def __init__(self, ideas):
        counts = Counter(word for idea in ideas for word in set(terms(idea.question)))
        self.weights = {word: 1 + math.log((1 + len(ideas)) / (1 + count)) for word, count in counts.items()}
        self.docs = [(idea, self.vector(idea.question)) for idea in ideas]

    def vector(self, text):
        v = {word: self.weights[word] * n for word, n in Counter(terms(text)).items() if word in self.weights}
        norm = math.sqrt(sum(x ** 2 for x in v.values()))
        return {word: x / norm for word, x in v.items()}

    def suggest(self, text, n):
        query = self.vector(text)
        def score(doc):
            return sum(query.get(word, 0) * value for word, value in doc[1].items())
        return [row[0] for row in sorted(self.docs, key=score, reverse=True)[:n] if score(row) > 0]


def exercise():
    existing = [Idea(i.id, i.sensitivity, i.question("en")) for i in catalogue()]
    model = Retrieval((*existing, *CANDIDATES))
    single, paired = [], []
    for a, b in SCENES:
        single.append(model.suggest(a + " " + b, 2))
        paired.append(model.suggest(a, 1) + model.suggest(b, 1))
    return {"joint": single, "paired": paired}


def _code(index, idea):
    content = json.dumps(["discovery-v2", SCENES[index], idea.question], ensure_ascii=False)
    return sha256(content.encode()).hexdigest()[:24]


def review_sheet(arms):
    return dict(sorted({
        _code(index, idea): {"context": SCENES[index], "question": idea.question}
        for arm in arms.values() for index, scene in enumerate(arm) for idea in scene
    }.items()))


def report(arms, *, reviews=None):
    """Usefulness requires two independent, complete blinded sheets. Binary judgments only."""
    keys = review_sheet(arms).keys()
    if reviews is not None and (len(reviews) < 2 or any(
            sheet.keys() != keys or any(type(x) is not bool for x in sheet.values()) for sheet in reviews)):
        raise ValueError("Incomplete review")
    metrics = {}
    for arm, scenes in arms.items():
        ideas = [item for scene in scenes for item in scene]
        distinct = set(ideas)
        prompts = {_code(idx, item) for idx, scene in enumerate(scenes) for item in scene}
        metrics[arm] = {
            "nominations": len(ideas),
            "additional_distinct_topics": len(distinct.intersection(CANDIDATES)),
            "duplicates": len(ideas) - len(distinct),
            "repeated_within_scene": sum(len(s) - len(set(s)) for s in scenes),
            "sensitivity": dict(Counter(item.sensitivity for item in ideas)),
            "culturally_useful_unanimous": None if reviews is None else
                sum(all(sheet[k] for sheet in reviews) for k in prompts) / len(prompts),
            "retrieval_calls": len(scenes) * (2 if arm == "paired" else 1),
            "provider_cost_eur": 0,
        }
    return metrics


if __name__ == "__main__":
    print(json.dumps(report(exercise()), indent=2))
