"""Build, reuse and retire immutable vector generations."""

import hashlib
import math
import time

from .eligibility import build_match_metadata
from .live_refresh_records import snapshot_data
from ..utils.incremental_refresh import answer_fingerprint, embedding_recipe, previous_answer_entries
from ..utils.matching_policy import parameters_for_claim

NAMESPACE = "adaptive-marriage-v1"
MAX_STATEMENTS = 512
MAX_ANSWER_CACHE_ENTRIES = 2048


def vector_id(user, generation, question_id, index):
    """Different attempts can never overwrite each other's vector IDs."""
    payload = "\0".join((user, generation, question_id, str(index)))
    return hashlib.sha256(payload.encode()).hexdigest()


class RefreshVectors:
    def build_vectors(self, claim, previous=None):
        source = claim["source"]
        model = parameters_for_claim(claim, self.args)["embedding_model"]
        # The cache manifest is published atomically with its vector generation.
        # Each new generation owns its IDs even if values came from an older one.
        claim["answer_cache"] = []
        if not source["eligible"]:
            self.store.register_vectors(claim, [])
            return []
        entries = previous_answer_entries(previous or {}, model=model)
        work = []
        for question_id, qa in sorted(source["questions"].items()):
            if not isinstance(qa, dict):
                raise ValueError("Invalid answer record")
            answer = qa.get("answer")
            if answer is None or (isinstance(answer, str) and not answer.strip()):
                continue
            if not isinstance(answer, str):
                raise ValueError("Non-text answer record")
            question = qa.get("question") or question_id
            if not isinstance(question, str):
                raise ValueError("Non-text question record")
            if len(work) >= MAX_ANSWER_CACHE_ENTRIES:
                raise RuntimeError("Adaptive pilot answer-cache limit exceeded")
            fingerprint = answer_fingerprint(claim["user"], question_id, question, answer, model=model)
            cached = entries.get(question_id)
            if cached and cached["fingerprint"] != fingerprint:
                cached = None
            work.append((question_id, question, answer, fingerprint, cached))

        # Fetch only vectors for unchanged answers, in batches. A cache read
        # failure is a miss, never a reason to treat missing data as empty.
        reused = {}
        reuse_ids = [identifier for _, _, _, _, cached in work if cached
                     for identifier in cached["vectorIds"]]
        if reuse_ids:
            try:
                reused = {row[0]: row for row in self.load_vectors({
                    "generationId": previous["generationId"], "vectorIds": reuse_ids,
                })}
            except Exception:
                self.answer_cache_fetch_errors.inc()

        rows = []
        profile_metadata = build_match_metadata(source["profile"])
        for question_id, question, answer, fingerprint, cached in work:
            self.heartbeat(claim)
            prepared = []
            if cached is not None:
                for identifier in cached["vectorIds"]:
                    row = reused.get(identifier)
                    if row is None:
                        break
                    _, vector, metadata = row
                    if (metadata.get("user_id") != claim["user"]
                            or metadata.get("original_question_id") != question_id
                            or metadata.get("facet") not in ("attribute", "preference")):
                        break
                    prepared.append((metadata["facet"], vector))
                else:
                    # A valid empty parse is reusable too.
                    self.answer_cache_hits.inc()
                    cached = True
                if cached is not True:
                    cached = None
                    prepared = []
            if cached is None:
                self.answer_cache_misses.inc()
                statements = self.parser._get_statements_from_llm(question, answer)
                if not isinstance(statements, list):
                    raise RuntimeError("Answer parsing did not produce statements")
                if len(rows) + len(statements) > MAX_STATEMENTS:
                    raise RuntimeError("Adaptive pilot statement limit exceeded")
                for statement in statements:
                    self.heartbeat(claim)
                    facet = statement.get("facet")
                    text = statement.get("statement_text")
                    if facet not in ("attribute", "preference") or not isinstance(text, str) or not text.strip():
                        raise RuntimeError("Malformed parsed statement")
                    self.embedding_calls.inc()
                    embedding = self.embedder._get_embedding(f"Question: {question} [SEP] Statement: {text}", model=model)
                    if not embedding or any(not math.isfinite(x) for x in embedding):
                        raise RuntimeError("Invalid statement embedding")
                    if "embedding_measurements" in claim:
                        measured = getattr(self.embedder, "last_request_metrics", None)
                        if isinstance(measured, dict):
                            claim["embedding_measurements"].append(dict(measured))
                    prepared.append((facet, embedding))

            if len(rows) + len(prepared) > MAX_STATEMENTS:
                raise RuntimeError("Adaptive pilot statement limit exceeded")
            ids = []
            for index, (facet, embedding) in enumerate(prepared):
                identifier = vector_id(claim["user"], claim["attempt_id"], question_id, index)
                metadata = {
                    **profile_metadata,
                    "user_id": claim["user"], "original_question_id": question_id,
                    "facet": facet, "generation_id": claim["attempt_id"],
                }
                ids.append(identifier)
                rows.append((identifier, embedding, metadata))
            claim["answer_cache"].append({
                "questionId": question_id, "fingerprint": fingerprint, "vectorIds": ids,
            })

        self.statement_count.update(len(rows))
        # Persist the ID list before writing, even if a later batch fails.
        self.store.register_vectors(claim, [row[0] for row in rows])
        def upsert(batch):
            self.heartbeat(claim)
            return self.index.upsert(vectors=batch, namespace=NAMESPACE, timeout=30)
        for _ in self.upsert_batching.execute(rows, upsert, metrics=lambda size, ok: self.observe_batch("upsert", size, ok)):
            pass
        return rows

    def load_vectors(self, active):
        rows = []
        for identifiers, response in self.fetch_batching.execute(
            active.get("vectorIds", []), lambda batch: self.index.fetch(ids=batch, namespace=NAMESPACE),
            metrics=lambda size, ok: self.observe_batch("fetch", size, ok),
        ):
            found = response.vectors
            if set(found) != set(identifiers):
                raise RuntimeError("Vector generation not yet fully visible")
            for identifier in identifiers:
                vector = found[identifier]
                metadata = dict(vector.metadata or {})
                if metadata.get("generation_id") != active["generationId"]:
                    raise RuntimeError("Unexpected vector generation")
                values = list(vector.values)
                if not values or any(not math.isfinite(x) for x in values):
                    raise RuntimeError("Malformed stored vector")
                rows.append((identifier, values, metadata))
        return rows

    def current_vectors(self, claim):
        previous = snapshot_data(self.store.active_ref(claim["user"]).get())
        model = parameters_for_claim(claim, self.args)["embedding_model"]
        if (previous.get("sourceVersions") == claim["source"]["versions"]
                and previous.get("embeddingRecipe") == embedding_recipe(model)):
            return previous, self.load_vectors(previous)
        rows = self.build_vectors(claim, previous)
        ids = [row[0] for row in rows]
        # Verify visibility before making this generation eligible for retrieval.
        if ids:
            # Pinecone visibility is asynchronous. Bound retries before activation.
            for attempt in range(5):
                try:
                    self.load_vectors({"generationId": claim["attempt_id"], "vectorIds": ids})
                    break
                except RuntimeError:
                    if attempt == 4:
                        raise
                    time.sleep(2 ** attempt)
        active, _ = self.store.activate_vectors(claim, ids)
        if active["generationId"] != claim["attempt_id"]:
            rows = self.load_vectors(active)
        # Retired and abandoned IDs remain fenced out of queries immediately;
        # physical deletion is delayed and retried from the durable ledger.
        return active, rows

    def cleanup_retired_vectors(self):
        if time.monotonic() - self.last_cleanup < 60:
            return
        self.last_cleanup = time.monotonic()
        try:
            for doc in self.store.cleanup_candidates():
                ids = self.store.fence_cleanup(doc.id)
                if ids is None:
                    continue
                if ids:
                    self.ensure_index()
                for _ in self.delete_batching.execute(
                    ids, lambda batch: self.index.delete(ids=batch, namespace=NAMESPACE, timeout=30),
                    metrics=lambda size, ok: self.observe_batch("delete", size, ok),
                ):
                    pass
                self.store.mark_cleaned(doc.id)
        except Exception:
            self.orphan_cleanup_errors.inc()
