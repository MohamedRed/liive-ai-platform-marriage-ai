"""Exercise the Firebase callable wrapper in-process with loopback Auth and Firestore."""
import json
import logging
import os
from pathlib import Path
import secrets
import sys
from unittest.mock import patch


def check(value):
    if not value:
        raise ValueError("Invalid local video result")


def serve():
    project = "demo-just-married"
    check(os.environ.get("FIREBASE_AUTH_EMULATOR_HOST") == "127.0.0.1:9198")
    check(os.environ.get("FIRESTORE_EMULATOR_HOST") == "127.0.0.1:8876")
    check(os.environ.get("GCLOUD_PROJECT") == project)
    key, secret = "local-check", secrets.token_hex(32)
    url = "wss://video.example.invalid"
    os.environ.update(FIREBASE_CONFIG=json.dumps({"projectId": project}), JM_IDENTITY_ENVIRONMENT="sandbox",
                      JM_SUPERVISED_VIDEO="sandbox", LIVEKIT_API_KEY=key, LIVEKIT_API_SECRET=secret,
                      LIVEKIT_WEBSOCKET_URL=url)

    from flask import Flask, request
    from google.auth.credentials import AnonymousCredentials
    from livekit import api

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "functions-python"))
    with patch("google.auth.default", return_value=(AnonymousCredentials(), project)):
        from main import livekitToken

        app = Flask(__name__)

        @app.post("/livekitToken")
        def handle():
            return livekitToken(request)

        client = app.test_client()
        verifier = api.TokenVerifier(key, secret)
        for line in sys.stdin:
            payload = json.loads(line)
            data = payload["body"]["data"]
            check(list(data) == ["revision"])
            response = client.post("/livekitToken", json=payload["body"],
                                   headers={"Authorization": payload["auth"]})
            body = response.get_json()
            if response.status_code == 200:
                unsigned = client.post("/livekitToken", json=payload["body"])
                check(unsigned.status_code == 401 and unsigned.get_json()["error"]["status"] == "UNAUTHENTICATED")
                grant = body["result"]
                claims = verifier.verify(grant["accessToken"])
                check(grant["seat"] == claims.identity and grant["room"] == claims.video.room)
                check(grant["revision"] == data["revision"] and grant["url"] == url)
                check(claims.video.room_join and claims.room_config.max_participants == 2)
                check(claims.video.can_publish and claims.video.can_subscribe)
                check(not claims.video.can_publish_data and not claims.video.room_admin)
                check(not claims.video.can_update_own_metadata)
                check(claims.video.can_publish_sources == ["microphone", "camera"])
                agents = [(agent.agent_name, json.loads(agent.metadata)) for agent in claims.room_config.agents]
                bridge = ("jm-supervised-bridge", {"revision": grant["revision"]})
                check(agents == ([bridge] if claims.identity == "seat-0" else []))
            elif response.status_code == 403:
                check("result" not in body and body["error"]["status"] == "PERMISSION_DENIED")
            else:
                check(response.status_code == 400 and body["error"]["status"] == "FAILED_PRECONDITION")
            # Only the private test pipe receives callable payloads.
            reply = {"index": payload["index"], "status": response.status_code, "body": body}
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    serve()
