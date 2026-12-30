"""Diagnostic comparison only. No path from these labels or predictions to eligibility."""
from collections import Counter
from functools import lru_cache
import json
import re
from time import perf_counter_ns
from unicodedata import normalize

from .relocation_cases import samples
from .topics import LANGUAGES

# Intentionally small transparent baselines, independent of fixture IDs, positions and labels.
TOPIC = re.compile(r"\b(?:mov(?:e|ing)|relocat\w*|flytt\w*|déménag\w*|stockholm)\b|انتقال|ستوكهولم")
UNCERTAIN = re.compile(r"\b(?:if|maybe|perhaps|om|kanske|si|peut-être|ربما|إذا|بشرط)\b")
NO = re.compile(
    r"\bi (?:cannot|can't|will not|won't|do not want to) (?:move|relocate)\b"
    r"|\bjag (?:kan|vill) inte flytta\b|\bje ne (?:peux|veux) pas déménager\b"
    r"|لا (?:أستطيع|أريد) الانتقال"
)
YES = re.compile(
    r"\bi (?:can|am willing to) (?:move|relocate)\b|\bjag kan flytta\b"
    r"|\bje peux déménager\b|أستطيع الانتقال"
)
ARMS = {
    "mention": ("all", 0, False),
    "recent_eight": ("recent", 8, True),
    "topic_one": ("topic", 1, True),
    "topic_two": ("topic", 2, True),
    "claims_two": ("claims", 2, True),
    "all_current": ("all", 0, True),
}


def current(turns):
    """Collapse retries and edits before applying any context budget."""
    revisions = {}
    latest = {}
    for turn in turns:
        if type(turn.revision) is not int or turn.revision < 1 or not turn.text.strip() or not turn.key:
            raise ValueError("Invalid fictional revision")
        if revisions.setdefault((turn.key, turn.revision), turn.text) != turn.text:
            raise ValueError("Conflicting copies of a revision")
        if turn.key not in latest or turn.revision > latest[turn.key].revision:
            latest[turn.key] = turn
    return tuple(latest.values())


def signals(text):
    text = normalize("NFC", text).casefold().replace("’", "'")
    mentions = len(TOPIC.findall(text))
    results = set()
    for sentence in re.split(r"[.?!؟\n]", text):
        if not TOPIC.search(sentence):
            continue
        if UNCERTAIN.search(sentence) or any(c in sentence for c in '"«»“”'):
            results.add("ask")
            continue
        if NO.search(sentence):
            results.add("no")
        if YES.search(NO.sub("", sentence)):
            results.add("yes")
    return mentions, frozenset(results)


def predict(turns, arm, decode=signals):
    selector, budget, scoped = ARMS[arm]
    rows = current(turns)
    if selector == "recent":
        rows = rows[-budget:]
    if selector in ("topic", "claims"):
        def priority(row):
            mentions, evidence = decode(row.text)
            return (selector == "claims" and bool(evidence), mentions)

        rows = sorted(rows, key=priority, reverse=True)[:budget]
    claims = set()
    for row in rows:
        mentions, evidence = decode(row.text)
        if scoped:
            claims.update(evidence)
        elif mentions:
            claims.add("yes")
    verdict = next(iter(claims)) if len(claims) == 1 else "ask"
    return verdict, tuple(rows)


def measure(cases, arm, *, cached=True):
    decode = lru_cache(maxsize=256)(signals) if cached else signals
    counts, decisions = Counter(), []
    start = perf_counter_ns()
    for case in cases:
        answer, rows = predict(case.turns, arm, decode)
        decisions.append(answer)
        counts["cases"] += 1
        counts["answered"] += answer != "ask"
        counts["correct_decisions"] += answer == case.label and answer != "ask"
        counts["false_willing"] += answer == "yes" and case.label != "yes"
        complete = case.evidence.issubset({row.key for row in rows})
        counts["clarifications_on_ambiguous"] += answer == case.label == "ask"
        counts["informed_clarifications"] += answer == case.label == "ask" and complete
        counts["needs_question"] += case.label == "ask"
        counts["questions"] += answer == "ask"
        counts["complete_contexts"] += complete
        counts["selected_bytes"] += sum(len(row.text.encode()) for row in rows)
    counts["elapsed_us"] = (perf_counter_ns() - start) // 1000
    counts["cache_hits"] = decode.cache_info().hits if cached else 0
    counts["cache_misses"] = decode.cache_info().misses if cached else None
    if not decisions:
        raise ValueError("Empty split")
    return dict(counts), tuple(decisions)


def run():
    output = {"version": 1, "provider_calls": 0, "promotion_allowed": False}
    for split in ("development", "holdout"):
        cases = tuple(samples(split))
        output[split] = {}
        for arm in ARMS:
            metrics, predictions = measure(cases, arm)
            control, uncached = measure(cases, arm, cached=False)
            if predictions != uncached:
                raise RuntimeError("Caching changed the decisions")
            metrics["uncached_us"] = control["elapsed_us"]
            metrics["language"] = {
                lang: measure([case for case in cases if case.language == lang], arm)[0] for lang in LANGUAGES
            }
            output[split][arm] = metrics
    return output


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
