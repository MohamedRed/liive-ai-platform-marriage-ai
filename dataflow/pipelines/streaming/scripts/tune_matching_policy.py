"""Scheduled, isolated model evaluation and atomic policy publication.

Requires workload credentials, a restricted reviewed-fictional GCS feed and
an explicit logical model-call budget. Does not read users' Firestore answers.
"""

from __future__ import annotations

import argparse
import json
import time
from uuid import uuid4

from google.cloud import firestore, storage

from ..transforms.live_refresh_store import RefreshStore, snapshot_data
from ..transforms.reranking import read_pdf_from_firebase
from ..utils import access_secret
from ..utils.automatic_matching_tuner import validate_reviewed_bundle, evaluate_neighbours
from ..utils.compatibility_benchmark import provider_models
from ..utils.matching_policy import POLICY_SCHEMA, MAX_POLICY_AGE_SECONDS, validated_parameters

CONTROL = "MATCHING_REFRESH_CONTROL"
AUDIT = "MATCHING_POLICY_EXPERIMENTS"
USED = "MATCHING_POLICY_USED_HOLDOUTS"
MAX_INPUT_BYTES = 5_000_000


def now_us():
    return int(time.time() * 1_000_000)


def load_bundle(client, uri):
    if not uri.startswith("gs://") or "/" not in uri[5:]:
        raise ValueError("Use a restricted gs://bucket/object reviewed benchmark")
    bucket, name = uri[5:].split("/", 1)
    blob = client.bucket(bucket).get_blob(name)
    if blob is None:
        return None
    if blob.size is None or blob.size > MAX_INPUT_BYTES:
        raise ValueError("Reviewed benchmark exceeds input limit")
    return json.loads(blob.download_as_bytes(if_generation_match=blob.generation))


def reserve_experiment(db, store, dataset, holdout_keys, attempt):
    """Consume holdout sources before paid calls; a crash cannot retune on them."""
    used_refs = [db.collection(USED).document(key) for key in holdout_keys]
    run_ref = db.collection(AUDIT).document(attempt)

    @firestore.transactional
    def apply(tx):
        if any(ref.get(transaction=tx).exists for ref in used_refs):
            return None
        incumbent = store.matching_policy(tx)
        raw = snapshot_data(store.matching_policy_ref().get(transaction=tx))
        revision = raw.get("revision", 0)
        if type(revision) is not int or revision < 0:
            raise ValueError("Invalid stored policy revision")
        for used_ref in used_refs:
            tx.create(used_ref, {"dataset": dataset, "attempt": attempt,
                                "reservedAt": firestore.SERVER_TIMESTAMP})
        tx.create(run_ref, {"dataset": dataset, "holdout_source_keys": len(holdout_keys),
                            "incumbentKey": incumbent["key"], "status": "running",
                            "createdAt": firestore.SERVER_TIMESTAMP})
        return incumbent, revision

    return apply(db.transaction())


def publish_result(db, store, attempt, dataset, incumbent, raw_revision,
                   result, instruction_hash, evaluated_at_us):
    """CAS against the entire current effective policy and raw revision."""
    ref = store.matching_policy_ref()
    audit = db.collection(AUDIT).document(attempt)

    @firestore.transactional
    def apply(tx):
        current = store.matching_policy(tx)
        raw = snapshot_data(ref.get(transaction=tx))
        if current["key"] != incumbent["key"] or raw.get("revision", 0) != raw_revision:
            tx.update(audit, {"status": "superseded", "finishedAt": firestore.SERVER_TIMESTAMP})
            return "superseded"
        if result["hard_failure"]:
            # The live policy is not changed by a failed offline experiment.
            tx.update(audit, {"status": "blocked_hard_violations", "summary": result,
                              "finishedAt": firestore.SERVER_TIMESTAMP})
            return "blocked_hard_violations"
        if not result["incumbent_validated"]:
            raise ValueError("Missing validated incumbent")
        parameters = validated_parameters(result["parameters"])
        # If neither a change nor a learned incumbent exists, keep the built-in
        # baseline instead of creating a redundant runtime policy document.
        if not result["promote"] and incumbent["revision"] == 0:
            tx.update(audit, {"status": "retain_baseline", "summary": result,
                              "finishedAt": firestore.SERVER_TIMESTAMP})
            return "retain_baseline"
        revision = raw_revision + 1 if result["promote"] else incumbent["revision"]
        if not result["promote"] and (parameters != incumbent["parameters"]
                                     or instruction_hash != incumbent["instructions_sha256"]):
            raise ValueError("Incumbent validation changed its parameters or instructions")
        # Keep a revision for revalidation with unchanged parameters; new
        # configurations always create a new monotonic revision.
        tx.set(ref, {"schema": POLICY_SCHEMA, "revision": revision,
                     "parameters": parameters, "runtime_recipe": store.matching_recipe,
                     "provenance": "reviewed_fictional_provider_evaluation",
                     "reviewed_dataset": dataset, "instructions_sha256": instruction_hash,
                     "evaluated_at_us": evaluated_at_us,
                     "valid_until_us": evaluated_at_us + MAX_POLICY_AGE_SECONDS * 1_000_000,
                     "revoked": False, "experiment": attempt,
                     "updatedAt": firestore.SERVER_TIMESTAMP})
        tx.update(audit, {"status": result["decision"], "summary": result,
                          "publishedRevision": revision,
                          "finishedAt": firestore.SERVER_TIMESTAMP})
        return result["decision"]

    return apply(db.transaction())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--dataset-uri", required=True)
    parser.add_argument("--pdf-bucket", required=True)
    parser.add_argument("--pdf-instructions-path", default="agent-instructions-1.0.pdf")
    parser.add_argument("--adaptive-rerank-model", default="gpt-6-luna")
    parser.add_argument("--adaptive-rerank-effort", default="none", choices=("none", "low", "medium"))
    parser.add_argument("--adaptive-rerank-temperature", type=float, default=0.3)
    parser.add_argument("--adaptive-rerank-max-tokens", type=int, default=4096)
    parser.add_argument("--top-k", type=int, default=20)
    parser.add_argument("--rerank-top-n", type=int, default=10)
    parser.add_argument("--weight-preference-fulfillment", type=float, default=1.0)
    parser.add_argument("--weight-attribute-similarity", type=float, default=0.4)
    parser.add_argument("--max-model-calls", type=int, required=True)
    args = parser.parse_args()
    if args.max_model_calls < 1:
        parser.error("--max-model-calls must be positive")
    db = firestore.Client(project=args.project)
    store = RefreshStore(db, args)
    bundle = load_bundle(storage.Client(project=args.project), args.dataset_uri)
    if bundle is None:
        print("No reviewed benchmark available; no model calls or policy changes")
        return 0
    development, holdout, dataset, holdout_keys = validate_reviewed_bundle(bundle, now_us())
    attempt = uuid4().hex
    reservation = reserve_experiment(db, store, dataset, holdout_keys, attempt)
    if reservation is None:
        print("Holdout already consumed; awaiting a fresh reviewed batch")
        return 0
    incumbent, raw_revision = reservation
    try:
        instructions = read_pdf_from_firebase(args.project, args.pdf_bucket, args.pdf_instructions_path)
        import hashlib
        instructions_hash = hashlib.sha256(instructions.encode()).hexdigest()
        if incumbent["instructions_sha256"] is not None and instructions_hash != incumbent["instructions_sha256"]:
            store.invalidate_matching_policy({"matching_policy": incumbent})
            raise RuntimeError("Instructions changed; evaluate a fresh batch against the deployment baseline")
        models = provider_models(instructions, args.adaptive_rerank_model,
                                 api_key=access_secret(args.project, "OPENAI_API_KEY"))
        result = evaluate_neighbours(development, holdout, models, incumbent["parameters"], args.max_model_calls)
        decision = publish_result(db, store, attempt, dataset, incumbent, raw_revision, result,
                                  models.model_info["instructions_sha256"], now_us())
        print(json.dumps({"decision": decision, "summary": result}, allow_nan=False))
        return int(result["hard_failure"])
    except Exception as exc:
        # Do not log benchmark profiles, instructions, or provider credentials.
        db.collection(AUDIT).document(attempt).set({
            "status": "failed", "error_type": type(exc).__name__,
            "finishedAt": firestore.SERVER_TIMESTAMP,
        }, merge=True)
        print(f"Matching experiment failed: {type(exc).__name__}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
