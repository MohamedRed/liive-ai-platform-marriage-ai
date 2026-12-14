"""Durable work and fenced, versioned publication for adaptive pilot refreshes.

Firestore is authoritative. An attempt never mutates another attempt's vectors
or evidence. Pointer changes and final results use transactions that re-read
the request fence and exact source document versions. Recovery messages are
wakeups, not answer snapshots. Do not run this and the legacy consumer together.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from ..common.definitions import COLLECTIONS
from .eligibility import is_profile_matchable, verification_is_verified
from ..utils.incremental_refresh import embedding_recipe, restore_query_cache
from ..utils.matching_policy import defaults_from_args, runtime_recipe, resolve_policy

QUEUE = "MATCHING_REFRESH_QUEUE"
ACTIVE = "MATCHING_REFRESH_ACTIVE"
CONTROL = "MATCHING_REFRESH_CONTROL"
EVIDENCE = "MATCHING_REFRESH_EVIDENCE"
VECTOR_LEDGER = "MATCHING_REFRESH_VECTOR_LEDGER"
CLEANUP_GRACE_SECONDS = 900
LEASE_SECONDS = 300
RECONCILE_SECONDS = 900
MAX_ACTIVE_USERS = 200


class SupersededRefresh(RuntimeError):
    """The source or candidate version changed; rebuild from current state."""


def utcnow():
    return datetime.now(timezone.utc)


def snapshot_version(snapshot):
    return snapshot.update_time.isoformat() if snapshot.exists else None


def snapshot_data(snapshot):
    return (snapshot.to_dict() or {}) if snapshot.exists else {}


def owns_attempt(queue, claim, now):
    return (
        queue.get("pending") is True
        and queue.get("requestId") == claim["request_id"]
        and queue.get("attemptId") == claim["attempt_id"]
        and queue.get("leaseUntil") is not None
        and queue["leaseUntil"] > now
    )


class RefreshStore:
    def __init__(self, db, args=None):
        self.db = db
        self.matching_defaults = defaults_from_args(args)
        self.matching_recipe = runtime_recipe(args)

    def queue_ref(self, user):
        return self.db.collection(QUEUE).document(user)

    def active_ref(self, user):
        return self.db.collection(ACTIVE).document(user)

    def catalog_ref(self):
        return self.db.collection(CONTROL).document("catalog")

    def policy_ref(self):
        return self.db.collection(CONTROL).document("interval")

    def matching_policy_ref(self):
        return self.db.collection(CONTROL).document("matching_parameters")

    def matching_policy(self, transaction=None, now=None):
        document = snapshot_data(self.matching_policy_ref().get(transaction=transaction))
        return resolve_policy(document, int((now or utcnow()).timestamp() * 1_000_000),
                              defaults=self.matching_defaults, recipe=self.matching_recipe)

    def invalidate_matching_policy(self, claim):
        """Only revoke the exact incompatible revision, never a newer policy."""
        @firestore.transactional
        def apply(tx):
            if self.matching_policy(tx)["key"] != claim["matching_policy"]["key"]:
                return False
            tx.update(self.matching_policy_ref(), {
                "revoked": True, "revoked_reason": "instructions_changed",
                "revokedAt": firestore.SERVER_TIMESTAMP,
            })
            return True
        return apply(self.db.transaction())

    def source(self, user, transaction=None):
        names = (
            COLLECTIONS["MARRIAGE"]["QAS"],
            COLLECTIONS["USERS"]["USER_INFO"],
            COLLECTIONS["MARRIAGE"]["IDENTITY_VERIFICATIONS"],
            COLLECTIONS["MARRIAGE"]["USER_WALI_RELATION_VERIFICATIONS"],
        )
        docs = [
            self.db.collection(name).document(user).get(transaction=transaction)
            for name in names
        ]
        qa, profile, identity, wali = map(snapshot_data, docs)
        questions = qa.get("questions", {})
        if not isinstance(questions, dict):
            raise ValueError("Invalid authoritative Q&A map")
        profile = {**profile, "id": user} if docs[1].exists else None
        return {
            "user": user,
            "versions": [snapshot_version(doc) for doc in docs],
            "questions": questions,
            "profile": profile,
            "identity": identity,
            "wali": wali,
            "eligible": bool(
                is_profile_matchable(profile)
                and verification_is_verified(identity)
                and verification_is_verified(wali)
            ),
        }

    def wake(self, user, recovery=False):
        """Accept a wakeup idempotently; do not replace a newer producer token."""
        ref = self.queue_ref(user)
        token = uuid4().hex

        @firestore.transactional
        def apply(tx):
            data = snapshot_data(ref.get(transaction=tx))
            if data.get("pending") is True:
                return True
            if recovery and not data:
                return False
            source = self.source(user, tx)
            catalog = snapshot_data(self.catalog_ref().get(transaction=tx)).get("revision", 0)
            policy = self.matching_policy(tx)
            if (
                data.get("completedVersions") == source["versions"]
                and data.get("completedCatalogRevision") == catalog
                and data.get("completedEmbeddingRecipe") == embedding_recipe()
                and data.get("completedMatchingPolicy") == policy["key"]
            ):
                # Periodic reconciliation stays enrolled without rerunning AI.
                tx.set(ref, {"nextRecoveryAt": utcnow() + timedelta(seconds=RECONCILE_SECONDS)}, merge=True)
                return False
            tx.set(ref, {
                "pending": True, "requestId": token, "attemptId": None,
                "leaseUntil": None, "nextRecoveryAt": utcnow(),
                "updatedAt": firestore.SERVER_TIMESTAMP,
            }, merge=True)
            return True

        return apply(self.db.transaction())

    def claim(self, user):
        ref = self.queue_ref(user)
        attempt = uuid4().hex

        @firestore.transactional
        def apply(tx):
            data = snapshot_data(ref.get(transaction=tx))
            now = utcnow()
            if not data.get("pending"):
                return None, None
            lease = data.get("leaseUntil")
            if lease is not None and lease > now:
                return None, lease
            source = self.source(user, tx)
            claim = {
                "user": user, "request_id": data["requestId"],
                "attempt_id": attempt, "source": source,
                "matching_policy": self.matching_policy(tx, now),
            }
            until = now + timedelta(seconds=LEASE_SECONDS)
            tx.set(ref, {"attemptId": attempt, "leaseUntil": until, "nextRecoveryAt": until}, merge=True)
            return claim, until

        return apply(self.db.transaction())

    def assert_claim(self, tx, claim):
        user = claim["user"]
        queue = snapshot_data(self.queue_ref(user).get(transaction=tx))
        if not owns_attempt(queue, claim, utcnow()):
            raise SupersededRefresh("Refresh lease or request was superseded")
        if self.source(user, tx)["versions"] != claim["source"]["versions"]:
            raise SupersededRefresh("Authoritative source changed")

    def renew(self, claim):
        """Keep long-running current work alive; a superseded lease cannot renew."""
        ref = self.queue_ref(claim["user"])

        @firestore.transactional
        def apply(tx):
            self.assert_claim(tx, claim)
            until = utcnow() + timedelta(seconds=LEASE_SECONDS)
            tx.set(ref, {"leaseUntil": until, "nextRecoveryAt": until}, merge=True)
            return until

        return apply(self.db.transaction())

    def vector_ref(self, generation):
        return self.db.collection(VECTOR_LEDGER).document(generation)

    def register_vectors(self, claim, vector_ids):
        """Record immutable IDs before any external upsert for crash recovery."""
        ref = self.vector_ref(claim["attempt_id"])

        @firestore.transactional
        def apply(tx):
            self.assert_claim(tx, claim)
            existing = snapshot_data(ref.get(transaction=tx))
            if existing and (existing.get("state") != "staged" or existing.get("vectorIds") != vector_ids):
                raise SupersededRefresh("Vector attempt has already been fenced")
            tx.set(ref, {
                "userId": claim["user"], "vectorIds": vector_ids, "state": "staged",
                "cleanupAfter": utcnow() + timedelta(seconds=LEASE_SECONDS + CLEANUP_GRACE_SECONDS),
            })

        apply(self.db.transaction())

    def activate_vectors(self, claim, vector_ids):
        """Only a complete, current vector generation becomes queryable."""
        user = claim["user"]
        ref = self.active_ref(user)
        generation = claim["attempt_id"]

        @firestore.transactional
        def apply(tx):
            self.assert_claim(tx, claim)
            previous = snapshot_data(ref.get(transaction=tx))
            catalog = snapshot_data(self.catalog_ref().get(transaction=tx))
            if (previous.get("sourceVersions") == claim["source"]["versions"]
                    and previous.get("embeddingRecipe") == embedding_recipe()):
                return previous, []
            ledger_ref = self.vector_ref(generation)
            ledger = snapshot_data(ledger_ref.get(transaction=tx))
            if ledger.get("state") != "staged" or ledger.get("vectorIds") != vector_ids:
                raise SupersededRefresh("Vector generation not registered or fenced")
            active = {
                "generationId": generation,
                "sourceVersions": claim["source"]["versions"],
                "vectorIds": list(vector_ids),
                "eligible": claim["source"]["eligible"],
                "embeddingRecipe": embedding_recipe(),
                "answerCache": claim["answer_cache"],
            }
            tx.set(ref, active)
            tx.set(ledger_ref, {"state": "active", "cleanupAfter": firestore.DELETE_FIELD}, merge=True)
            if previous.get("generationId"):
                tx.set(self.vector_ref(previous["generationId"]), {
                    "userId": user, "vectorIds": previous.get("vectorIds", []),
                    "state": "retired",
                    "cleanupAfter": utcnow() + timedelta(seconds=CLEANUP_GRACE_SECONDS),
                }, merge=True)
            tx.set(self.catalog_ref(), {"revision": int(catalog.get("revision", 0)) + 1}, merge=True)
            return active, previous.get("vectorIds", [])

        return apply(self.db.transaction())

    def cleanup_candidates(self):
        return self.db.collection(VECTOR_LEDGER).where(
            filter=FieldFilter("cleanupAfter", "<=", utcnow())
        ).order_by("cleanupAfter").limit(10).stream()

    def fence_cleanup(self, generation):
        """Never delete IDs of an active generation or a still-owned attempt."""
        ref = self.vector_ref(generation)

        @firestore.transactional
        def apply(tx):
            entry = snapshot_data(ref.get(transaction=tx))
            if not entry or entry.get("state") == "cleaned":
                return None
            active = snapshot_data(self.active_ref(entry["userId"]).get(transaction=tx))
            queue = snapshot_data(self.queue_ref(entry["userId"]).get(transaction=tx))
            if active.get("generationId") == generation:
                tx.set(ref, {"state": "active", "cleanupAfter": firestore.DELETE_FIELD}, merge=True)
                return None
            if (queue.get("attemptId") == generation and queue.get("leaseUntil")
                    and queue["leaseUntil"] > utcnow()):
                tx.set(ref, {"cleanupAfter": queue["leaseUntil"] + timedelta(seconds=CLEANUP_GRACE_SECONDS)}, merge=True)
                return None
            # Activation only accepts a staged record; this fence is permanent.
            tx.set(ref, {"state": "deleting",
                         "cleanupAfter": utcnow() + timedelta(seconds=CLEANUP_GRACE_SECONDS)}, merge=True)
            return entry.get("vectorIds", [])

        return apply(self.db.transaction())

    def mark_cleaned(self, generation):
        self.vector_ref(generation).set({
            "state": "cleaned", "cleanupAfter": firestore.DELETE_FIELD,
            "cleanedAt": firestore.SERVER_TIMESTAMP,
        }, merge=True)

    def candidate_snapshot(self, user):
        """Bound the initial pilot; fail closed rather than silently truncate."""
        revision = snapshot_data(self.catalog_ref().get()).get("revision", 0)
        docs = list(self.db.collection(ACTIVE).limit(MAX_ACTIVE_USERS + 1).stream())
        if len(docs) > MAX_ACTIVE_USERS:
            raise RuntimeError("Adaptive pilot active-user limit exceeded")
        candidates = {}
        for doc in docs:
            if doc.id == user:
                continue
            active = snapshot_data(doc)
            if (not active.get("eligible") or not active.get("vectorIds")
                    or active.get("embeddingRecipe") != embedding_recipe()):
                continue
            source = self.source(doc.id)
            if not source["eligible"] or source["versions"] != active.get("sourceVersions"):
                continue
            candidates[doc.id] = {"active": active, "source": source}
        return revision, candidates

    def read_query_cache(self, user, context, now_seconds):
        """Only read evidence referenced by a successfully published pointer."""
        root = self.db.collection(EVIDENCE).document(user)
        pointer = snapshot_data(root.get())
        generation = pointer.get("activeGenerationId")
        if not isinstance(generation, str) or not generation:
            return {}
        ref = root.collection("generations").document(generation)
        header = snapshot_data(ref.get())
        if header.get("retrievalContext") != context:
            return {}
        documents = [(doc.id, snapshot_data(doc))
                     for doc in ref.collection("candidate_scores").stream()]
        return restore_query_cache(header, documents, context, now_seconds)

    def write_evidence(self, claim, candidates):
        """Write immutable attempt-specific evidence before publishing a pointer."""
        generation = claim["attempt_id"]
        ref = (self.db.collection(EVIDENCE).document(claim["user"])
               .collection("generations").document(generation))
        # Each document has bounded evidence; no raw interview text is stored here.
        batch = self.db.batch()
        batch.set(ref, {"generationId": generation, "createdAt": firestore.SERVER_TIMESTAMP,
                        "sourceVersions": claim["source"]["versions"],
                        "retrievalContext": claim.get("retrieval_context"),
                        "queryCache": claim.get("query_cache", []),
                        "matchingPolicyKey": claim.get("matching_policy", {}).get("key")})
        for candidate_id, data in candidates.items():
            batch.set(ref.collection("candidate_scores").document(candidate_id), data)
        batch.commit()

    def finish(self, claim, active, catalog_revision, candidate_versions, match_payload, suggestion_payload):
        """Atomically publish evidence and results only for current snapshots."""
        user = claim["user"]
        queue_ref = self.queue_ref(user)
        match_ref = self.db.collection(COLLECTIONS["MARRIAGE"]["MATCHES"]).document(user)
        suggestion_ref = self.db.collection(COLLECTIONS["MARRIAGE"]["NEXT_QUESTION_SUGGESTIONS"]).document(user)
        evidence_pointer = self.db.collection(EVIDENCE).document(user)

        @firestore.transactional
        def apply(tx):
            self.assert_claim(tx, claim)
            if snapshot_data(self.active_ref(user).get(transaction=tx)).get("generationId") != active["generationId"]:
                raise SupersededRefresh("Source vector generation changed")
            catalog = snapshot_data(self.catalog_ref().get(transaction=tx)).get("revision", 0)
            if catalog != catalog_revision:
                raise SupersededRefresh("Candidate catalog changed during refresh")
            for candidate_id, expected in candidate_versions.items():
                source = self.source(candidate_id, tx)
                manifest = snapshot_data(self.active_ref(candidate_id).get(transaction=tx))
                if not source["eligible"] or source["versions"] != expected["versions"] or manifest.get("generationId") != expected["generation_id"]:
                    raise SupersededRefresh("Candidate evidence changed during refresh")

            # Reject work evaluated with a superseded or expired scoring policy.
            policy = claim["matching_policy"]
            if self.matching_policy(tx)["key"] != policy["key"]:
                raise SupersededRefresh("Matching policy changed during refresh")
            # All reads precede writes, including the current match document.
            existing = snapshot_data(match_ref.get(transaction=tx))
            changed = existing.get("matchWriteFingerprint") != match_payload.get("matchWriteFingerprint")
            policy_fields = {"matchingPolicyKey": policy["key"],
                             "matchingPolicyRevision": policy["revision"]}
            if changed:
                tx.set(match_ref, {**match_payload, **policy_fields}, merge=True)
            elif existing.get("matchingPolicyKey") != policy["key"]:
                tx.set(match_ref, policy_fields, merge=True)
            if suggestion_payload is not None:
                tx.set(suggestion_ref, suggestion_payload, merge=True)
            tx.set(evidence_pointer, {
                "activeGenerationId": claim["attempt_id"],
                "sourceVersions": claim["source"]["versions"],
                "vectorGenerationId": active["generationId"],
                "catalogRevision": catalog_revision,
                **policy_fields,
                "updatedAt": firestore.SERVER_TIMESTAMP,
            })
            tx.set(queue_ref, {
                "pending": False, "attemptId": None, "leaseUntil": None,
                "completedVersions": claim["source"]["versions"],
                "completedCatalogRevision": catalog_revision,
                "completedEmbeddingRecipe": embedding_recipe(),
                "completedMatchingPolicy": policy["key"],
                "nextRecoveryAt": utcnow() + timedelta(seconds=RECONCILE_SECONDS),
                "updatedAt": firestore.SERVER_TIMESTAMP,
            }, merge=True)
            return changed

        return apply(self.db.transaction())

    def release_failed(self, claim, delay_seconds):
        ref = self.queue_ref(claim["user"])

        @firestore.transactional
        def apply(tx):
            data = snapshot_data(ref.get(transaction=tx))
            # Do not clear a newer request or successor's lease.
            if data.get("requestId") != claim["request_id"] or data.get("attemptId") != claim["attempt_id"]:
                return False
            tx.set(ref, {
                "attemptId": None, "leaseUntil": None,
                "nextRecoveryAt": utcnow() + timedelta(seconds=delay_seconds),
            }, merge=True)
            return True

        return apply(self.db.transaction())

    def publish_policy(self, decision):
        ref = self.policy_ref()

        @firestore.transactional
        def apply(tx):
            old = snapshot_data(ref.get(transaction=tx))
            if old.get("report_end_us", 0) >= decision["report_end_us"]:
                return False
            tx.set(ref, {
                key: decision[key] for key in (
                    "report_end_us", "recommended_interval_seconds",
                    "sample_count", "reason", "estimated_relative_improvement",
                ) if key in decision
            })
            return True

        return apply(self.db.transaction())
