"""Firebase admission to isolated, supervised video rooms."""
import os
from urllib.parse import urlsplit

from firebase_admin import firestore, initialize_app
from firebase_functions import https_fn

from video_authorization import (
    MatchVideoAuthorizationError, authorize_supervised_video_room, parse_supervised_video_request, require,
)
from video_token import sign_admission

app = initialize_app()


@https_fn.on_call(secrets=["LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "LIVEKIT_WEBSOCKET_URL"])
def livekitToken(req: https_fn.CallableRequest):
    if req.auth is None or not req.auth.uid or (req.auth.token or {}).get("firebase", {}).get("sign_in_provider") == "anonymous":
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.UNAUTHENTICATED, message="Sign in to continue.",
        )
    try:
        revision = parse_supervised_video_request(req.data)
        require(os.environ.get("JM_IDENTITY_ENVIRONMENT") == "sandbox")
        require(os.environ.get("JM_SUPERVISED_VIDEO") == "sandbox")
        authorization = authorize_supervised_video_room(firestore.client(), revision, req.auth.uid)
        url = os.environ.get("LIVEKIT_WEBSOCKET_URL", "")
        endpoint = urlsplit(url)
        require(endpoint.scheme == "wss" and endpoint.hostname and not endpoint.username and not endpoint.password)
        key = os.environ.get("LIVEKIT_API_KEY")
        secret = os.environ.get("LIVEKIT_API_SECRET")
        require(key and secret)
        return {"accessToken": sign_admission(authorization, key, secret), "url": url, "room": authorization.room}
    except MatchVideoAuthorizationError as exc:
        raise https_fn.HttpsError(code=https_fn.FunctionsErrorCode.FAILED_PRECONDITION, message=str(exc)) from exc
