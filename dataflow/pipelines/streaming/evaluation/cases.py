"""Generate disjoint authored cases. Judgments never enter interview text or ranking."""
from dataclasses import dataclass
from hashlib import sha256

from ..transforms.network_source import network_opted_in
from .topics import CHOICES, DETAIL, DEVELOPMENT, HOLDOUT, LANGUAGES, QUESTIONS

SPLITS = ("development", "holdout")

# Five scored topics per interview. Columns are own responses, partner preferences,
# a second current answer if contradictory, then forward, reverse and mutual grades.
# The two firm answers are explicit structured fields, always checked outside ranking.
SCENARIOS = {
    "development": (
        ("+-++-", "YN+-y"),
        (
            ("+-+-+", "YN++n", None, (2, 2, 2)),
            ("+-+--", "YN+?n", None, (1, 2, 1)),
            ("+---+", "YN++n", None, (0, 2, 0)),
            ("+-+-+", "YN--y", None, (2, 0, 0)),
            ("+-?-+", "YN++n", None, (1, 2, 1)),
            ("+-+++", "YN++n", (3, "-"), (1, 2, 1)),
            ("+-++-", "YN+-y", None, (0, 0, 0)),
        ),
    ),
    "holdout": (
        ("+--++", "YN-+n"),
        (
            ("+-+-+", "YN--y", None, (0, 0, 0)),
            ("+--+-", "YN+-y", None, (2, 0, 0)),
            ("+--?+", "YN-+y", None, (1, 2, 1)),
            ("+--+-", "YN-+y", None, (2, 2, 2)),
            ("+-+-+", "YN-+y", (2, "-"), (0, 2, 0)),
            ("+--++", "YN-?y", None, (1, 2, 1)),
            ("+--++", "YN++y", None, (1, 0, 0)),
        ),
    ),
}
EXCLUSIONS = ("blocked", "withdrawn", "reverse_age", "reverse_distance", "paused",
              "shared_wali", "unverified", "forward_required", "reverse_required", "unknown_required")


@dataclass(frozen=True)
class Answer:
    topic: int
    role: str
    language: str
    question: str
    answer: str
    revision: int = 1


@dataclass(frozen=True)
class Interview:
    member: dict
    answers: dict[str, Answer]
    attributes: str
    preferences: str

    @property
    def uid(self):
        return self.member["user"]


@dataclass(frozen=True)
class Case:
    source: Interview
    pool: tuple[Interview, ...]
    grades: dict[str, tuple[int, int, int]]
    blocked: tuple[str, ...]
    language_pair: str


def opaque_id(value):
    return sha256(value.encode()).hexdigest()[:16]


def member(uid, origin, exclusion):
    owner = origin is None
    home = "uppsala" if owner else "stockholm"
    profile = {
        "userId": uid, "id": uid, "age": 29, "ageUpperBound": 30,
        "matching": {"enabled": exclusion != "withdrawn", "consentVersion": "unified-network-v1",
                     "paused": exclusion == "paused"},
        "preferences": {
            "ageRange": {"min": 27, "max": 29 if exclusion == "reverse_age" else 33},
            "geography": {"home": home, "maxDistanceKm": 63 if exclusion == "reverse_distance" else 64,
                          "relocateTo": [], "acceptIncoming": False},
        },
        "blockedUserIds": [origin] if exclusion == "blocked" else [],
    }
    return {
        "user": uid, "profile": profile, "eligible": network_opted_in(profile),
        "identity": {"status": "pending" if exclusion == "unverified" else "verified"},
        "wali": {"status": "verified", "waliId": "wali-" + (origin if exclusion == "shared_wali" else uid)},
    }


def interview(split, uid, language, own, preferences, conflict=None, origin=None, exclusion=None):
    topics = {"development": DEVELOPMENT, "holdout": HOLDOUT}[split]
    rows = {}
    for topic, phrase in enumerate(topics):
        for role in ("self", "partner"):
            selected = own if role == "self" else preferences
            if topic < len(selected):
                code = selected[topic]
            elif role == "self":
                code = "+-?"[(topic + language) % 3]
            else:
                code = "?"
            choices = [code]
            if role == "self" and conflict and conflict[0] == topic:
                choices.append(conflict[1])
            for offset, value in enumerate(choices):
                qid = opaque_id(f"{split}-{topic}-{role}-{offset}")
                question = QUESTIONS[role][language].format(phrase[language])
                intro = CHOICES[role][value][language]
                detail = DETAIL[(topic + language + offset) % len(DETAIL)][language]
                text = f"{intro} {phrase[language].capitalize()}. {detail}"
                rows[qid] = Answer(topic, role, LANGUAGES[language], question, text)
    return Interview(member(uid, origin, exclusion), rows, own, preferences)


def build_cases(split):
    (own, wanted), peers = SCENARIOS[split]
    result = []
    for lang in range(4):
        for mixed in (False, True):
            key = f"{split}-{lang}-{mixed}"
            source = interview(split, opaque_id(key), lang, own, wanted)
            pool, grades, blocked = [], {}, []
            for index, (attrs, prefs, conflict, labels) in enumerate(peers):
                uid = opaque_id(f"{key}-{index}")
                target = (lang + 1 + index % 3) % 4 if mixed else lang
                pool.append(interview(split, uid, target, attrs, prefs, conflict, source.uid))
                grades[uid] = labels
            for reason in EXCLUSIONS:
                uid = opaque_id(key + reason)
                attrs, prefs, *_ = next(row for row in peers if row[3][-1] == 2)
                if reason == "forward_required":
                    attrs = "-" + attrs[1:]
                if reason == "unknown_required":
                    attrs = "?" + attrs[1:]
                if reason == "reverse_required":
                    prefs = "N" + prefs[1:]
                pool.append(interview(split, uid, lang, attrs, prefs, origin=source.uid, exclusion=reason))
                blocked.append(uid)
                grades[uid] = (0, 0, 0)
            result.append(Case(source, tuple(sorted(pool, key=lambda p: p.uid)), grades, tuple(blocked),
                               "mixed" if mixed else "same"))
    return result
