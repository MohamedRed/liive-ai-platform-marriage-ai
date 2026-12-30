"""Compare transparent offline readers of single-topic free-text interview excerpts."""
from collections import Counter
import json
import re
from unicodedata import normalize

from .cases import SPLITS
from .interview_turns import current
from .topics import LANGUAGES

# Each pair gives a preference for and against the same behavior in a prospective partner.
LEVELS = (
    (("require", "exclude"), r"must|non-negotiable|måste|får inte|doit|dois|exige|يجب|أشترط"),
    (("important_for", "important_against"), r"important|viktigt|يهمني|المهم"),
    (("prefer", "avoid"), r"prefer|helst|föredrar|préfère|أفضل"),
)
FIRM = LEVELS[0][0]
POSITIVE = {pair[0] for pair, _ in LEVELS}
LABELS = tuple(label for pair, _ in LEVELS for label in pair) + ("ask", "unstated")
ARMS = ("keywords", "scoped", "negation")
PARTNER = re.compile(r"\b(?:partner|spouse|conjoint|شريك\w*)\b")
NEGATIVE = re.compile(r"\b(?:not|doesn't|without|inte|utan|pas|sans|ألا|لا)\b")
DOUBT = re.compile(
    r"\b(?:if|maybe|unsure|unless|om|kanske|osäker|si|peut-être|hésite|ربما|إذا|بشرط)\b|[?؟]"
)
REPORTED = re.compile(r"""["«»“”]|\b(?:said|says|sa|säger|dit|قال|يقول)\b""")
DENIED_FORCE = re.compile(
    r"\b(?:not (?:important|required)|don't (?:mind|require|prefer)|doesn't have to|"
    r"inte (?:viktigt|ett krav)|måste inte|pas (?:important|obligatoire)|"
    r"لا (?:أشترط|يهمني|يجب|أفضل))\b"
)


# Exploratory arm developed after seeing the public holdout. Distinguish a
# negated demand from a negated behavior, and avoid resolving double negatives.
SOFTENER = re.compile(
    r"\b(?:without (?:requiring|insisting on|demanding) it|utan att kräva det|"
    r"sans (?:l'imposer|l'exiger|en faire une obligation)|دون أن (?:أشترط|أفرض) ذلك)\b"
)
NEVER = re.compile(r"\b(?:never|aldrig|jamais|أبدا|أبدًا)\b")


def _polarity(sentence, pair):
    soft = SOFTENER.search(sentence)
    if soft and pair == FIRM:
        return "ask"
    behavior = SOFTENER.sub("", sentence)
    negatives = len(NEGATIVE.findall(behavior)) + len(NEVER.findall(behavior))
    return pair[negatives] if negatives < 2 else "ask"


def _signal(sentence, arm):
    if arm != "keywords":
        if REPORTED.search(sentence) or not PARTNER.search(sentence):
            return None
        if DOUBT.search(sentence) or DENIED_FORCE.search(sentence):
            return "ask"
    for pair, cue in LEVELS:
        if re.search(r"\b(?:" + cue + r")\b", sentence):
            if arm == "negation":
                return _polarity(sentence, pair)
            return pair[int(bool(NEGATIVE.search(sentence)))]
    return None


def predict(turns, arm):
    """Read only confirmed text. The question, language, split and reference labels are withheld."""
    if arm not in ARMS:
        raise ValueError("Invalid preference method")
    claims = set()
    for row in current(turns):
        text = normalize("NFC", row.text).casefold().replace("’", "'")
        for sentence in re.split(r"[.!\n]", text):
            state = _signal(sentence, arm)
            if state is not None:
                claims.add(state)
    return next(iter(claims)) if len(claims) == 1 else "ask"


def compare(rows):
    counts = Counter()
    for expected, decision in rows:
        if expected not in LABELS or decision not in LABELS or decision == "unstated":
            raise ValueError("Unknown decision")
        clear = expected not in ("ask", "unstated")
        resolved = decision != "ask"
        both = clear and resolved
        wrong_side = (expected in POSITIVE) != (decision in POSITIVE)
        counts["cases"] += 1
        counts["clear"] += clear
        counts["decisions"] += resolved
        counts["correct_decisions"] += both and expected == decision
        counts["polarity_errors"] += both and wrong_side
        counts["strength_errors_only"] += both and not wrong_side and expected != decision
        counts["firm"] += expected in FIRM
        counts["correct_firm"] += expected in FIRM and expected == decision
        counts["missed_firm"] += expected in FIRM and expected != decision
        counts["false_firm"] += decision in FIRM and expected != decision
        counts["uncertain"] += expected == "ask"
        counts["resolved_uncertainty"] += expected == "ask" and resolved
        counts["unstated"] += expected == "unstated"
        counts["misattributed"] += expected == "unstated" and resolved
        counts["unnecessary_questions"] += clear and not resolved
        counts["questions"] += not resolved
    if not counts:
        raise ValueError("Empty split")
    return dict(counts)


def measure(cases, arm):
    return compare((case.label, predict(case.turns, arm)) for case in cases)


def run():
    from .preference_cases import samples
    result = {"version": 1, "provider_requests": 0, "promotion_allowed": False, "reviewed": False}
    for split in SPLITS:
        cases = tuple(samples(split))
        result[split] = {}
        for arm in ARMS:
            language = {lang: measure((c for c in cases if c.language == lang), arm) for lang in LANGUAGES}
            result[split][arm] = {**measure(cases, arm), "language": language}
    return result


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
