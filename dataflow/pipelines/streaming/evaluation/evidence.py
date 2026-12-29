"""Offline controls for authored answers only. No provider or runtime policy access."""
from collections import Counter
from functools import lru_cache
from math import sqrt
import re
import unicodedata

from ..transforms.network_source import eligible_pair
from ..utils.profile_context import CONTEXT_ANSWER_LIMITS, profile_text
from .topics import CHOICES, DETAIL, DEVELOPMENT, HOLDOUT, LANGUAGES, QUESTIONS


def meets_requirements(source, target):
    for topic, preference in enumerate(source.preferences):
        if preference in "YN" and target.attributes[topic] != ("+" if preference == "Y" else "-"):
            return False
    return True


def allowed(a, b):
    return (eligible_pair(a.member, b.member) and eligible_pair(b.member, a.member)
            and meets_requirements(a, b) and meets_requirements(b, a))


def parse_choice(row):
    """Recover one explicit localized option. Arbitrary prose is never classified."""
    if row.language not in LANGUAGES or row.role not in CHOICES:
        raise ValueError("Unknown interview format")
    index = LANGUAGES.index(row.language)
    if type(row.topic) is not int or not 0 <= row.topic < len(DEVELOPMENT):
        raise ValueError("Unknown topic")
    phrases = [topics[row.topic][index] for topics in (DEVELOPMENT, HOLDOUT)]
    matched = [p for p in phrases if row.question == QUESTIONS[row.role][index].format(p)]
    if len(matched) != 1:
        raise ValueError("Unknown question")
    matches = [key for key, variants in CHOICES[row.role].items()
               if any(row.answer == f"{variants[index]} {matched[0].capitalize()}. {detail[index]}"
                      for detail in DETAIL)]
    if len(matches) != 1:
        raise ValueError("Unsupported response")
    return matches[0]


def lexical(text, mode):
    words = re.findall(r"\w+", unicodedata.normalize("NFC", text.casefold()))
    if mode == "word":
        return Counter(words)
    if mode == "trigram":
        return Counter(word[i:i + 3] for word in words for i in range(len(word) - 2))
    raise ValueError("Unknown representation")


def cosine(a, b):
    dot = sum(a[word] * b[word] for word in a.keys() & b.keys())
    norm = sqrt(sum(v*v for v in a.values()) * sum(v*v for v in b.values()))
    return dot / norm if norm else 0.0


def importance(value):
    return {"+": 3, "-": 3, "y": 1, "n": 1, "?": 0, "Y": 0, "N": 0}[value]


def selected(person, counterpart, limit):
    if limit not in CONTEXT_ANSWER_LIMITS:
        raise ValueError("Unsupported context limit")
    questions, priorities = {}, {}
    for qid, row in person.answers.items():
        questions[qid] = {"question": row.question, "answer": row.answer}
        wanted = person.preferences if row.role == "partner" else counterpart.preferences
        priorities[qid] = importance(wanted[row.topic]) if row.topic < len(wanted) else 0
    context = profile_text({"questions": questions}, priorities, limit)
    # Never present one side of a contradiction as the only answer.
    incomplete = {(row.role, row.topic) for row in person.answers.values()
                  if f"Q: {row.question}\nA: {row.answer}" not in context}
    return {qid: row for qid, row in person.answers.items() if (row.role, row.topic) not in incomplete}


class Reader:
    """One bounded in-memory cache per experiment arm and split."""
    def __init__(self, cache=True):
        capacity = 1024 if cache else 0
        self.decode = lru_cache(capacity)(parse_choice)
        self.vector = lru_cache(capacity)(lexical)

    def interpret(self, answers):
        claims = {}
        for row in answers.values():
            choices = claims.setdefault((row.role, row.topic), set())
            choices.add(self.decode(row))
        return {key: next(iter(values)) if len(values) == 1 else "conflict" for key, values in claims.items()}

    def similarity(self, source, target, mode):
        def render(person, role):
            return "\n".join(row.answer for _, row in sorted(person.answers.items()) if row.role == role)
        return cosine(self.vector(render(source, "partner"), mode), self.vector(render(target, "self"), mode))


def direction(wanted, attributes, weighted=True):
    """Uncertain or contradictory evidence contributes neither agreement nor disagreement."""
    net = total = known = 0
    for (role, topic), preference in wanted.items():
        if role != "partner" or preference == "conflict":
            continue
        weight = importance(preference)
        if not weight:
            continue
        if not weighted:
            weight = 1
        total += weight
        actual = attributes.get(("self", topic))
        if actual not in ("+", "-"):
            continue
        known += weight
        net += weight if (actual == "+") == (preference in "+y") else -weight
    return (net / total if total else 0.0, known / total if total else 0.0)


def score(reader, left, right, method, limit=0):
    if method in ("word", "trigram"):
        return ((reader.similarity(left, right, method) + reader.similarity(right, left, method)) / 2, 0)
    if method not in ("reciprocal", "one_way", "equal_weight"):
        raise ValueError("Unknown ranking method")
    first, second = selected(left, right, limit), selected(right, left, limit)
    a, b = reader.interpret(first), reader.interpret(second)
    forward, _ = direction(a, b, method != "equal_weight")
    reverse, _ = direction(b, a, method != "equal_weight")
    # Coverage and the number of responses do not multiply compatibility.
    utility = forward if method == "one_way" else (forward + reverse) / 2
    return utility, len(first) + len(second)


def followups(reader, source, target, skipped=(), budget=2):
    """Prioritize unresolved evidence without revisiting settled or skipped topics."""
    if type(budget) is not int or not 0 <= budget <= 2:
        raise ValueError("Outside the exercise's question budget")
    evidence = reader.interpret(target.answers)
    queue = []
    for topic, preference in enumerate(source.preferences):
        if not importance(preference) or topic in skipped:
            continue
        state = evidence.get(("self", topic))
        if state in (None, "?", "conflict"):
            queue.append((-importance(preference), state != "conflict", topic))
    return [topic for _, _, topic in sorted(queue)[:budget]]
