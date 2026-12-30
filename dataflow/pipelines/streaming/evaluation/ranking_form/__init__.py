"""Render a single, self-contained review copy. No external scripts or connections."""
from base64 import b64encode
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from string import Template

ROOT = Path(__file__).parent


def _digest(text):
    return b64encode(sha256(text.encode()).digest()).decode()


def render(packet):
    language = packet["scope"].split("-")[0]
    copy = json.loads((ROOT / "copy.json").read_text(encoding="utf-8"))[language]
    data = json.dumps({"packet": packet, "copy": copy}, ensure_ascii=False).replace("<", "\\u003c")
    css = (ROOT / "review.css").read_text(encoding="utf-8")
    script = (ROOT / "review.js").read_text(encoding="utf-8")
    return Template((ROOT / "index.html").read_text(encoding="utf-8")).substitute(
        language=language, direction="rtl" if language == "ar" else "ltr", title=escape(copy["title"]),
        css=css, script=script, data=data, css_hash=_digest(css), script_hash=_digest(script),
    )
