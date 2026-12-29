"""Offline editorial review and consent rehearsal. No participant storage or selection in production."""
import csv
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

VERSION = 1
LANGUAGES = ("en", "sv", "fr", "ar")
LEVELS = ("ordinary", "private", "sensitive")
ROOT = Path(__file__).with_name("catalogue")


def _index(path, columns):
    with path.open(encoding="utf8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != columns.split():
            raise ValueError(f"Unexpected catalogue columns in {path.name}")
        result = {}
        for row in reader:
            if None in row or any(not s or s.strip() != s for s in row.values()):
                raise ValueError(f"Invalid catalogue row in {path.name}")
            key = row[reader.fieldnames[0]]
            if key in result or not re.fullmatch(r"[a-zA-Z][a-z_0-9]+", key):
                raise ValueError(f"Invalid key in {path.name}")
            result[key] = row
        return result


@dataclass(frozen=True)
class Insight:
    id: str
    area: str
    sensitivity: str
    rationale: str
    review: str
    source: str
    title: str
    url: str
    scope: str
    wording: tuple

    @property
    def digest(self):
        body = {k: v for k, v in vars(self).items() if k != "review"}
        data = json.dumps([VERSION, body], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(data.encode()).hexdigest()

    def question(self, language, follow_up=False):
        if language not in LANGUAGES:
            raise ValueError("Unsupported language")
        return self.wording[LANGUAGES.index(language)][2 if follow_up else 1]


def catalogue(root=ROOT):
    sources = _index(root / "sources.csv", "key title url scope")
    for source in sources.values():
        url = urlsplit(source["url"])
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("Invalid source URL")
    topics = _index(root / "insights.csv", "id area sensitivity source rationale review")
    translations = {}
    for lang in LANGUAGES:
        items = _index(root / f"{lang}.csv", "id question follow_up")
        if items.keys() != topics.keys():
            raise ValueError(f"Translation mismatch for {lang}")
        lines = [r[k].casefold() for r in items.values() for k in ("question", "follow_up")]
        if len(set(lines)) != len(lines) or any(not line.endswith("؟" if lang == "ar" else "?") for line in lines):
            raise ValueError(f"Duplicate or incomplete wording for {lang}")
        translations[lang] = items
    result = []
    for key, topic in topics.items():
        if (not re.fullmatch("L6_[a-z_]+", key) or topic["source"] not in sources
                or topic["review"] not in {"proposed", "approved", "rejected"}
                or topic["sensitivity"] not in LEVELS):
            raise ValueError("Invalid catalogue entry")
        source = sources[topic["source"]]
        wording = tuple((lang, data[key]["question"], data[key]["follow_up"]) for lang, data in translations.items())
        result.append(Insight(**topic, title=source["title"], url=source["url"], scope=source["scope"], wording=wording))
    return tuple(result)


@dataclass(frozen=True)
class Prompt:
    id: str
    version: int
    digest: str
    language: str
    text: str
    follow_up: bool


class Rehearsal:
    """One optional session. Inputs are editorial decisions and choices, never answers."""

    def __init__(self, topics, *, history=(), covered_areas=(), limit=3):
        if type(limit) is not int or not 0 <= limit <= 3:
            raise ValueError("Invalid prompt limit")
        self._topics = tuple(topics)
        self._seen = set(history)
        self._covered = set(covered_areas)
        self._remaining = limit
        self._open = None

    def stop(self):
        self._remaining = 0
        self._open = None

    def next_prompt(self, language, approvals, *, opt_in, private=False, sensitive=False,
                    tired=False, action="next"):
        if tired is not False or opt_in is not True or self._remaining == 0:
            self.stop()
            return None
        if language not in LANGUAGES or action not in ("next", "skip", "follow_up"):
            raise ValueError("Invalid language or choice")
        prior = self._open
        self._open = None
        follow = action == "follow_up"
        for item in self._topics:
            if item.review != "approved" or approvals.get(item.id) != item.digest:
                continue
            if item.sensitivity == "private" and private is not True:
                continue
            if item.sensitivity == "sensitive" and sensitive is not True:
                continue
            if follow:
                if item != prior:
                    continue
            elif item.id in self._seen or item.area in self._covered:
                continue
            text = item.question(language, follow)
            self._seen.add(item.id)
            self._covered.add(item.area)
            self._remaining -= 1
            if not follow:
                self._open = item
            return Prompt(item.id, VERSION, item.digest, language, text, follow)
        return None


if __name__ == "__main__":
    for entry in catalogue():
        print(VERSION, entry.id, entry.review, entry.digest)
