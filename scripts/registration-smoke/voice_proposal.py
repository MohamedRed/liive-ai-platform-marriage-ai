"""Capture exactly the RPC emitted by the interview tool, without a provider."""
import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "livekit-openai-agent"))
from interview import Interview

participant = AsyncMock()
participant.perform_rpc.return_value = "discarded"
asyncio.run(Interview(participant, "fixture").propose(
    "Family", "How would you like to spend weekends together?", "Unreviewed draft about weekends."
))
call = participant.perform_rpc.call_args.kwargs
assert call["method"] == "review_interview_answer"
print(json.dumps(json.loads(call["payload"])))
