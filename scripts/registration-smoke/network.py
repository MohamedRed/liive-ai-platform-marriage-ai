"""Exercise the active Python store on documents written by the Node handlers."""
import os
import sys
from pathlib import Path

from google.cloud import firestore

from dataflow.pipelines.streaming.transforms.proposal_versions import stamp_proposals
from dataflow.pipelines.streaming.transforms.network_source import current_member, eligible_pair
from dataflow.pipelines.streaming.transforms.eligibility import is_candidate_hard_eligible
from dataflow.pipelines.streaming.transforms.live_refresh_store import RefreshStore
from dataflow.pipelines.streaming.transforms.live_refresh_records import SupersededRefresh

if os.environ.get("FIRESTORE_EMULATOR_HOST") != "127.0.0.1:8876" or not __debug__:
    raise RuntimeError("This check requires the local Firestore emulator and enabled assertions")

state, direct, invited = sys.argv[1:4]
db = firestore.Client(project="demo-just-married")
if state in ("admit", "deny"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "functions-python"))
    from video_authorization import MatchVideoAuthorizationError, authorize_supervised_video_room, digest
    revision = sys.argv[4]
    record = db.collection("MATCH_DECISIONS").document(digest(sorted([direct, invited]))).get().to_dict()
    rooms = set()
    for caller in record["members"] + record["walis"] + ["outsider", None]:
        try:
            grant = authorize_supervised_video_room(db, revision, caller)
        except MatchVideoAuthorizationError:
            assert state == "deny" or caller == "outsider"
        else:
            assert state == "admit" and caller != "outsider"
            if caller is not None:
                rooms.add(grant.room)
    assert len(rooms) == (4 if state == "admit" else 0)
    sys.exit(0)

store = RefreshStore(db)
left, right = store.source(direct), store.source(invited)

legacy_a, legacy_b = current_member(db, direct), current_member(db, invited)
assert legacy_a["versions"] == left["versions"] and legacy_b["versions"] == right["versions"]
assert eligible_pair(legacy_a, legacy_b) == (state in ("enrolled", "refresh"))
if state in ("enrolled", "refresh"):
    for owner, candidate in ((left, right), (right, left)):
        rows = [{"id": candidate["user"], "ai_score": 80, "suggested_questions": ["private"]}]
        stamped = stamp_proposals(rows, owner["user"], owner["versions"], {candidate["user"]: candidate["versions"]})
        db.document("MATCHES", owner["user"]).set({"matches": stamped})
if state in ("refresh", "excluded"):
    sys.exit(0)

if state == "registered":
    assert not left["eligible"] and not right["eligible"]
elif state == "unavailableWali":
    assert left["eligible"] and not right["eligible"] and not legacy_b["eligible"]
elif state == "underage":
    assert left["eligible"] and not right["eligible"]
    assert right["profile"]["age"] is None
elif state == "enrolled":
    for first, second in ((left, right), (right, left)):
        assert first["eligible"] and first["profile"]["age"] == 28
        assert is_candidate_hard_eligible(
            first["profile"], second["profile"], second["identity"], second["wali"])
    direct_claim, _ = store.claim(direct)
    if direct_claim:
        db.document("SMOKE_CLAIMS", direct).set({
            "user": direct, "request_id": direct_claim["request_id"], "attempt_id": direct_claim["attempt_id"],
            "source": {"versions": direct_claim["source"]["versions"]},
        })
    claim, _ = store.claim(invited)
    assert claim["source"]["eligible"]
    store.write_evidence(claim, {direct: {"score": 0.5}})
    # Keep only test state, outside the production source and queue collections.
    db.document("SMOKE_CLAIMS", invited).set({
        "user": invited, "request_id": claim["request_id"], "attempt_id": claim["attempt_id"],
        "source": {"versions": claim["source"]["versions"]},
    })
elif state == "preferenceEdit":
    assert left["eligible"] and right["eligible"]
    assert not is_candidate_hard_eligible(left["profile"], right["profile"], right["identity"], right["wali"])
    old = db.document("SMOKE_CLAIMS", direct).get().to_dict()
    try:
        store.renew(old)
    except SupersededRefresh:
        pass
    else:
        raise AssertionError("Edit did not invalidate pending work")
    incoming = db.document("SMOKE_CLAIMS", invited).get().to_dict()
    incoming["source"] = right
    store.active_ref(invited).set({"generationId": "invited"})
    store.active_ref(direct).set({"generationId": "direct"})
    try:
        store.finish(incoming, {"generationId": "invited"}, 0, {
            direct: {"generation_id": "direct", "versions": old["source"]["versions"]},
        }, {}, None)
    except SupersededRefresh as error:
        assert "Candidate evidence changed" in str(error)
    else:
        raise AssertionError("Candidate edit did not fence stale results")
    assert db.document("MATCHES", invited).get().get("matches")[0]["ai_score"] == 80
elif state in ("revoked", "withdrawn"):
    assert left["eligible"] and not right["eligible"]
    previous = db.document("SMOKE_CLAIMS", invited).get().to_dict()
    if state == "revoked" and right["profile"].get("userMetadata", {}).get("isDeleted") is True:
        assert not store.wake(invited)
        assert not store.wake(invited, recovery=True)
        assert store.claim(invited) == (None, None)
        assert not store.queue_ref(invited).get().exists
    try:
        store.write_evidence(previous, {direct: {"score": 0.1}})
    except SupersededRefresh:
        pass
    else:
        raise AssertionError("Stale matching evidence was written")
    try:
        store.renew(previous)
    except SupersededRefresh:
        print(f"Direct and referred accounts shared eligibility. Claim invalidated ({state}).")
    else:
        raise AssertionError("Stale match work was renewed")
else:
    raise ValueError("Unexpected lifecycle stage")
