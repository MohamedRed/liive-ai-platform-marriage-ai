"""Configuration shared by the Flex launcher and release checks."""
from __future__ import annotations

import re
from urllib.parse import urlsplit


def topic_path(project: str, topic: str) -> str:
    prefix = f"projects/{project}/topics/"
    name = topic.removeprefix(prefix)
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.~%+-]{2,254}", name) or name.startswith("goog"):
        raise ValueError("Expected a valid Pub/Sub topic in the selected project")
    return prefix + name


def validate_topics(project: str, immediate: str, delayed: str | None, adaptive: str) -> str:
    if adaptive not in {"true", "false"}:
        raise ValueError("Invalid adaptive mode")
    expected = topic_path(project, immediate)
    if delayed is not None:
        if expected == topic_path(project, delayed):
            raise ValueError("Immediate and delayed topics must be distinct")
    elif adaptive == "false":
        raise ValueError("Legacy delivery requires a delayed topic")
    return expected


def validate_callback(value: str | None) -> None:
    message = "Legacy delivery requires an HTTPS callback without credentials, query or fragment"
    if not value or any(char.isspace() or char in "\\?#" for char in value):
        raise ValueError(message)
    try:
        parts = urlsplit(value)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.port == 0 or parts.netloc.endswith(":")):
            raise ValueError(message)
    except ValueError:
        raise ValueError(message) from None
