"""Extract only validated routing fields from a matching message."""

import json
import re


def route_message(message):
    data = json.loads(message.data.decode("utf-8"))
    user = data.get("user_id")
    kind = data.get("event_type")
    if (not isinstance(user, str) or not user.strip() or user.strip() != user
            or "/" in user or len(user.encode("utf-8")) > 1500 or user in (".", "..")):
        raise ValueError("Invalid refresh user key")
    if kind not in ("qa_answer_updated", "matching_refresh_requested"):
        raise ValueError("Unknown refresh event type")
    attrs = getattr(message, "attributes", None) or {}
    if attrs.get("user_id", user) != user or attrs.get("event_type", kind) != kind:
        raise ValueError("Inconsistent refresh routing")
    if kind == "matching_refresh_requested":
        return user, None
    qa = data.get("triggering_qa")
    qid = qa.get("qa_id") if isinstance(qa, dict) else None
    if (not isinstance(qid, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", qid)
            or attrs.get("question_id", qid) != qid):
        raise ValueError("Invalid answer routing")
    return user, qid
