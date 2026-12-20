"""Voice tools can propose an answer. Only the participant client can commit one."""
from __future__ import annotations

import asyncio
from hashlib import sha256
import json
import unicodedata
from uuid import uuid4

from livekit import rtc

REVIEW_METHOD = "review_interview_answer"
MAX_BYTES = 14_000


class Interview:
    def __init__(self, participant: rtc.LocalParticipant, uid: str):
        self.participant = participant
        self.uid = uid
        self.reviewing = False

    async def request(self, method: str, data: dict, timeout: float = 10) -> str:
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if len(payload.encode()) > MAX_BYTES:
            return "unavailable"
        try:
            return await self.participant.perform_rpc(
                destination_identity=self.uid, method=method, payload=payload, response_timeout=timeout
            )
        except (rtc.RpcError, asyncio.TimeoutError):
            # Provider errors may contain user data. Never log or replay a draft.
            return "unavailable"

    async def propose(self, section: str, question: str, answer: str, question_id: str = "") -> str:
        if self.reviewing:
            return "Review already in progress"
        section, question, answer = section.strip(), question.strip(), answer.strip()
        if not (0 < len(question) <= 500 and 0 < len(section) <= 80 and 0 < len(answer) <= 2000):
            return "Invalid draft"
        key = " ".join(unicodedata.normalize("NFC", question).split()).lower().encode()
        draft = {
            "requestId": str(uuid4()),
            "questionId": question_id or "L3_" + sha256(key).hexdigest(),
            "section": section,
            "question": question,
            "answer": answer,
        }
        self.reviewing = True
        try:
            result = await self.request(REVIEW_METHOD, draft, timeout=150)
            return result if result in {"saved", "discarded", "expired"} else "unavailable"
        finally:
            self.reviewing = False
