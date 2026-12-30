"""Issue a short-lived join for one private room. Only the bridge crosses rooms."""
import json
from datetime import timedelta

from livekit import api

from video_authorization import require

BRIDGE = "jm-supervised-bridge"


def admission(authorization, key, secret, url):
    return {
        "accessToken": sign_admission(authorization, key, secret),
        "url": url, "room": authorization.room, "seat": f"seat-{authorization.slot}",
        "revision": authorization.revision,
    }


def sign_admission(authorization, key, secret):
    slot = authorization.slot
    require(slot in range(4))
    config = api.RoomConfiguration(max_participants=2, empty_timeout=60, departure_timeout=10)
    if slot == 0:
        config.agents.append(api.RoomAgentDispatch(
            agent_name=BRIDGE, metadata=json.dumps({"revision": authorization.revision})))
    token = (
        api.AccessToken(key, secret)
        .with_identity(f"seat-{slot}")
        .with_ttl(timedelta(seconds=60))
        .with_room_config(config)
        .with_grants(api.VideoGrants(
            room_join=True, room=authorization.room, can_publish=True, can_subscribe=True,
            can_publish_sources=["microphone", "camera"], can_publish_data=False,
            can_update_own_metadata=False,
        ))
    )
    return token.to_jwt()
