"""Transactional lifecycle of stored vector generations."""

from datetime import timedelta
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from .live_refresh_records import ACTIVE, VECTOR_LEDGER, LEASE_SECONDS, SupersededRefresh, snapshot_data, utcnow
from ..utils.incremental_refresh import embedding_recipe

CLEANUP_GRACE_SECONDS = 900
MAX_ACTIVE_USERS = 200


class VectorRegistry:
    def active_ref(self, user):
        return self.db.collection(ACTIVE).document(user)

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
        policy = claim["matching_policy"]
        recipe = embedding_recipe(policy["parameters"]["embedding_model"])

        @firestore.transactional
        def apply(tx):
            self.assert_claim(tx, claim)
            if self.matching_policy(tx)["key"] != policy["key"]:
                raise SupersededRefresh("Matching policy changed before vector activation")
            previous = snapshot_data(ref.get(transaction=tx))
            catalog = snapshot_data(self.catalog_ref().get(transaction=tx))
            if (previous.get("sourceVersions") == claim["source"]["versions"]
                    and previous.get("embeddingRecipe") == recipe):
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
                "embeddingRecipe": recipe,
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

    def candidate_snapshot(self, user, recipe, *, include_candidates=True):
        """Bound the initial pilot; fail closed rather than silently truncate."""
        revision = snapshot_data(self.catalog_ref().get()).get("revision", 0)
        if not include_candidates:
            return revision, {}
        docs = list(self.db.collection(ACTIVE).limit(MAX_ACTIVE_USERS + 1).stream())
        if len(docs) > MAX_ACTIVE_USERS:
            raise RuntimeError("Adaptive pilot active-user limit exceeded")
        candidates = {}
        for doc in docs:
            if doc.id == user:
                continue
            active = snapshot_data(doc)
            if not active.get("eligible") or not active.get("vectorIds"):
                continue
            source = self.source(doc.id)
            if not source["eligible"] or source["versions"] != active.get("sourceVersions"):
                continue
            if active.get("embeddingRecipe") != recipe:
                raise SupersededRefresh("Candidate embedding migration in progress")
            candidates[doc.id] = {"active": active, "source": source}
        return revision, candidates
