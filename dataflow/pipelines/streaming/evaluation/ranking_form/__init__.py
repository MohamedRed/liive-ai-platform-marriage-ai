"""Issue a self-contained offline copy of a fictional interview or editorial review."""
from base64 import b64encode
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from string import Template

ROOT = Path(__file__).parent
KINDS = {
    "jm-ranking-review-v1": "ranking",
    "jm-preference-review-v1": "preference",
    "jm-relocation-review-v1": "relocation",
    "jm-review-v1": "catalogue",
}


def _digest(text):
    return b64encode(sha256(text.encode()).digest()).decode()


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def render(packet):
    kind = KINDS[packet["schema"]]
    language = packet["scope"].split("-")[0]
    if kind == "catalogue" and language == "discovery":
        kind, language = "discovery", "en"
    copy = json.loads(_read("copy.json"))[language]
    if kind != "ranking":
        extra = json.loads(_read("reading.json"))[language]
        copy.update(extra["common"])
        copy.update(extra[kind])
    data = json.dumps({"packet": packet, "copy": copy}, ensure_ascii=False).replace("<", "\\u003c")
    css = _read("review.css")
    renderer = _read("ranking.js" if kind == "ranking" else "reading.js")
    script = "\n".join((_read("review.js"), renderer, "show(0, false);"))
    return Template(_read("index.html")).substitute(
        language=language, direction="rtl" if language == "ar" else "ltr", title=escape(copy["title"]),
        css=css, script=script, data=data, css_hash=_digest(css), script_hash=_digest(script),
    )
