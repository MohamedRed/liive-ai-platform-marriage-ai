"""Run the installed Beam worker against a real emulator delivery. No cloud endpoints."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

import apache_beam as beam
from apache_beam.io.gcp.pubsub import PubsubMessage
from apache_beam.options.pipeline_options import PipelineOptions
from apache_beam.testing.test_stream import TestStream
from apache_beam.testing.util import assert_that, equal_to
from google.cloud import firestore, pubsub_v1

from dataflow.pipelines.streaming.transforms import live_refresh_scheduler as scheduler
from dataflow.pipelines.streaming.transforms.live_refresh_worker import LiveRefreshWorker

PROJECT = "demo-jm-routing"


def receive(fixture):
    client = pubsub_v1.SubscriberClient()
    subscription = client.subscription_path(PROJECT, fixture["subscription"])
    messages = {}
    try:
        deadline = time.monotonic() + 25
        while len(messages) < 2 and time.monotonic() < deadline:
            response = client.pull(request={"subscription": subscription, "max_messages": 10}, timeout=10)
            for delivery in response.received_messages:
                msg = delivery.message
                if msg.attributes["user_id"] == fixture["uid"]:
                    messages[msg.attributes["event_type"]] = PubsubMessage(msg.data, dict(msg.attributes))
            if response.received_messages:
                client.acknowledge(request={
                    "subscription": subscription, "ack_ids": [m.ack_id for m in response.received_messages],
                })
    finally:
        client.close()
    answer, recovery = messages["qa_answer_updated"], messages["matching_refresh_requested"]
    assert answer.attributes["event_id"] == fixture["eventId"]
    assert answer.attributes["question_id"] == fixture["questionId"]
    wire = json.loads(answer.data)
    assert set(wire) == {"user_id", "event_type", "published_at", "triggering_qa"}
    assert wire["triggering_qa"] == {"qa_id": fixture["questionId"], "layer": 3}
    assert json.loads(recovery.data) == {"user_id": fixture["uid"], "event_type": "matching_refresh_requested"}
    assert scheduler.decode_request(answer) == (fixture["uid"], False)
    assert scheduler.decode_request(recovery) == (fixture["uid"], True)
    return answer, recovery


def exercise(fixture, answer, recovery):
    db = firestore.Client(project=PROJECT)
    uid = fixture["uid"]
    args = SimpleNamespace(project=PROJECT)
    store = scheduler.RefreshStore(db, args)
    assert store.source(uid)["eligible"] is False
    attempts = []
    refresh = LiveRefreshWorker.refresh

    def fail_once(worker, claim):
        attempts.append(claim["attempt_id"])
        assert claim["request_id"] == fixture["eventId"]
        assert claim["source"]["questions"][fixture["questionId"]]["answer"] == "Synthetic private answer"
        if len(attempts) == 1:
            raise RuntimeError("Injected transient failure before publication")
        return refresh(worker, claim)

    invalid = PubsubMessage(answer.data, {**answer.attributes, "user_id": "someone-else"})
    # Real processing-time Beam timers with a deterministic clock, advanced only by TestStream.
    stream = (TestStream().advance_watermark_to(0).add_elements([answer, invalid, recovery])
              .advance_processing_time(30).advance_processing_time(30)
              .add_elements([answer, recovery]).advance_processing_time(30).advance_watermark_to_infinity())
    options = PipelineOptions(["--runner=DirectRunner", "--streaming", "--direct_num_workers=1"])
    with patch.object(scheduler, "now_us", return_value=1_000_000), \
            patch.object(LiveRefreshWorker, "refresh", fail_once), \
            patch.object(LiveRefreshWorker, "ensure_models", side_effect=AssertionError) as models, \
            patch.object(LiveRefreshWorker, "ensure_index", side_effect=AssertionError) as index:
        with beam.Pipeline(options=options) as pipeline:
            results, errors = scheduler.build_live_refresh(pipeline | stream, args)
            assert_that(results, equal_to([{"changed": True}]), label="ExactlyOneCommit")
            assert_that(errors, equal_to([{
                "operation": "decode_live_refresh", "error_message": "Malformed refresh wakeup",
            }]), label="PrivateRoutingError")
        models.assert_not_called()
        index.assert_not_called()
    assert len(attempts) == len(set(attempts)) == 2
    state = store.queue_ref(uid).get().to_dict()
    assert state["pending"] is False and state["requestId"] == fixture["eventId"]
    assert state["completedVersions"] == store.source(uid)["versions"]
    assert state["attemptId"] is None and state["leaseUntil"] is None
    evidence = db.document("MATCHING_REFRESH_EVIDENCE", uid).get()
    assert evidence.get("activeGenerationId") == attempts[-1]
    assert db.document("MATCHES", uid).get().get("matches") == []
    assert db.document("NEXT_QUESTION_SUGGESTIONS", uid).get().get("nextSuggestedQuestionId") is None
    assert not store.wake(uid) and not store.wake(uid, recovery=True)
    db.close()


if __name__ == "__main__":
    if not __debug__ or os.environ.get("GCLOUD_PROJECT") != PROJECT or \
            os.environ.get("FIRESTORE_EMULATOR_HOST") != "127.0.0.1:8877" or \
            os.environ.get("PUBSUB_EMULATOR_HOST") != "127.0.0.1:8586":
        sys.exit("Dedicated local Firestore and Pub/Sub emulators required.")
    worker_root = Path(os.environ["WORKER_PACKAGE"]).resolve()
    assert Path(scheduler.__file__).resolve().is_relative_to(worker_root)
    output = subprocess.check_output(["node", str(Path(__file__).with_name("publish.cjs"))], timeout=60)
    fixture = json.loads(output.splitlines()[-1])
    exercise(fixture, *receive(fixture))
    print("Confirmed answer, publish failure, recovery, Beam retry, redacted rejection and replay passed.")
