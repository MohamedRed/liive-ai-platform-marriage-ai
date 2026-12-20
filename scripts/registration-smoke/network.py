"""Exercise the active Python store on documents written by the Node handlers."""
import os
import sys

from google.cloud import firestore

from dataflow.pipelines.streaming.transforms.eligibility import is_candidate_hard_eligible
from dataflow.pipelines.streaming.transforms.live_refresh_store import RefreshStore
from dataflow.pipelines.streaming.transforms.live_refresh_records import SupersededRefresh

if os.environ.get("FIRESTORE_EMULATOR_HOST") != "127.0.0.1:8876" or not __debug__:
    raise RuntimeError("This check requires the local Firestore emulator and enabled assertions")

state, direct, invited = sys.argv[1:]
db = firestore.Client(project="demo-just-married")
store = RefreshStore(db)
left, right = store.source(direct), store.source(invited)

if state == "registered":
    assert not left["eligible"] and not right["eligible"]
elif state == "underage":
    assert left["eligible"] and not right["eligible"]
    assert right["profile"]["age"] is None
elif state == "enrolled":
    for first, second in ((left, right), (right, left)):
        assert first["eligible"] and first["profile"]["age"] == 28
        assert is_candidate_hard_eligible(
            first["profile"], second["profile"], second["identity"], second["wali"])
    claim, _ = store.claim(invited)
    assert claim["source"]["eligible"]
    # Keep only test state, outside the production source and queue collections.
    db.document("SMOKE_CLAIMS", invited).set({
        "user": invited, "request_id": claim["request_id"], "attempt_id": claim["attempt_id"],
        "source": {"versions": claim["source"]["versions"]},
    })
elif state in ("revoked", "withdrawn"):
    assert left["eligible"] and not right["eligible"]
    previous = db.document("SMOKE_CLAIMS", invited).get().to_dict()
    try:
        store.renew(previous)
    except SupersededRefresh:
        print(f"Direct and referred accounts shared eligibility. Claim invalidated ({state}).")
    else:
        raise AssertionError("Stale match work was renewed")
else:
    raise ValueError("Unexpected lifecycle stage")
