"""Explicitly dispatched, private Just Married voice interviews."""
from __future__ import annotations

import asyncio
import json
import logging
import os
from uuid import UUID

from dotenv import load_dotenv
from google.genai import types
from livekit.agents import AgentServer, AgentSession, AutoSubscribe, JobContext, cli, room_io
from livekit.plugins import google

from counselor import Counselor, LANGUAGES
from interview import Interview

load_dotenv()
AGENT_NAME = "just-married-interview"
server = AgentServer(num_idle_processes=1, port=8081, log_level="INFO")


def dispatch_details(room: str, metadata: str) -> tuple[str, str]:
    data = json.loads(metadata)
    if not isinstance(data, dict) or data.get("room") != room:
        raise ValueError("Unexpected interview dispatch")
    uid = data.get("uid")
    if not isinstance(uid, str) or not uid.strip() or uid != uid.strip() or "/" in uid:
        raise ValueError("Invalid interview participant")
    session = UUID(room.removeprefix("jm-interview-"))
    if session.version != 4 or room != f"jm-interview-{session}":
        raise ValueError("Invalid interview room")
    language = data.get("language")
    if not isinstance(language, str) or language not in LANGUAGES:
        raise ValueError("Invalid interview language")
    return uid, language


def realtime_model(voice: str):
    # Vertex uses application default credentials with model access only.
    project, location, model = (os.getenv(key, "").strip() for key in (
        "GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION", "JM_VOICE_MODEL"
    ))
    if not all((project, location, model)):
        raise RuntimeError("Missing Vertex project, location or voice model")
    return google.realtime.RealtimeModel(
        vertexai=True, project=project, location=location, model=model, voice=voice,
        context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()),
    )


@server.rtc_session(agent_name=AGENT_NAME)
async def entrypoint(ctx: JobContext):
    uid, language = dispatch_details(ctx.job.room.name, ctx.job.metadata)
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    participant = await asyncio.wait_for(ctx.wait_for_participant(identity=uid), timeout=30)
    if participant.identity != uid or ctx.room.name != ctx.job.room.name:
        raise ValueError("Interview participant mismatch")

    interview = Interview(ctx.room.local_participant, uid)
    agent = Counselor(interview, realtime_model, language)
    session = AgentSession()
    ctx.add_shutdown_callback(session.aclose)
    try:
        await session.start(
            agent=agent, room=ctx.room, record=False,
            room_options=room_io.RoomOptions(
                participant_identity=uid, close_on_disconnect=True, delete_room_on_close=True,
                text_input=False, text_output=False, video_input=False,
            ),
        )
        await session.generate_reply()
    except BaseException:
        await session.aclose()
        raise


if __name__ == "__main__":
    logging.getLogger("livekit.agents").setLevel(logging.INFO)
    cli.run_app(server)
