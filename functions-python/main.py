"""Firebase admission to isolated, supervised video rooms."""
import os
from urllib.parse import urlsplit

from firebase_admin import firestore, initialize_app
from firebase_functions import https_fn

from video_authorization import (
    MatchVideoAuthorizationError, authorize_supervised_video_room, parse_supervised_video_request, require,
    verified_contact,
)
from video_token import admission

app = initialize_app()


@https_fn.on_call(secrets=["LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "LIVEKIT_WEBSOCKET_URL"])
def livekitToken(req: https_fn.CallableRequest):
    claims = req.auth.token if req.auth is not None else None
    firebase = claims.get("firebase") if isinstance(claims, dict) else None
    anonymous = isinstance(firebase, dict) and firebase.get("sign_in_provider") == "anonymous"
    if req.auth is None or not req.auth.uid or anonymous:
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.UNAUTHENTICATED, message="Sign in to continue.",
        )
    if not verified_contact(claims):
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.PERMISSION_DENIED, message="Sign in with a verified account.",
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
        return admission(authorization, key, secret, url)
    except MatchVideoAuthorizationError as exc:
        raise https_fn.HttpsError(code=https_fn.FunctionsErrorCode.FAILED_PRECONDITION, message=str(exc)) from exc
