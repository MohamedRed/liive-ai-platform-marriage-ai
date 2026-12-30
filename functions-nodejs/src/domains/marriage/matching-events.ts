import { logger } from "firebase-functions";
import * as admin from "firebase-admin";
import { firestore } from "firebase-admin";
import { PubSub } from "@google-cloud/pubsub";

import { isQuestionLayer } from "./request-validation";
import { QuestionLayer } from "@livve-1/database-types";

export const MATCHING_TOPIC_ENV = "USER_PROFILE_UPDATED_PUBSUB_TOPIC";
export const MATCHING_EVENT_OUTBOX_COLLECTION = "MATCHING_EVENT_OUTBOX";
export const MATCHING_REFRESH_QUEUE_COLLECTION = "MATCHING_REFRESH_QUEUE";
const REFRESH_RECOVERY_DELAY_MS = 5 * 60 * 1000;
const MAX_REPUBLISH_BATCH_SIZE = 25;
const MAX_REPUBLISH_ATTEMPTS = 5;

const pubSub = new PubSub();

/** Match the Dataflow default. Explicit false selects the legacy consumer. */
export function adaptiveRefreshEnabled(value: string | undefined = process.env.ADAPTIVE_REFRESH_LIVE): boolean {
  if (value === undefined || value === "" || value === "true") return true;
  if (value === "false") return false;
  throw new Error("ADAPTIVE_REFRESH_LIVE must be true or false.");
}

export type MatchingEventPayload = {
  event_type: "qa_answer_updated";
  user_id: string;
  triggering_qa: {
    qa_id: string;
    layer: QuestionLayer;
  };
  published_at: string;
};

export type MatchingEventParams = {
  userID: string;
  questionId: string;
  layer: QuestionLayer;
};

export function buildMatchingEventPayload(params: MatchingEventParams): MatchingEventPayload {
  return {
    event_type: "qa_answer_updated",
    user_id: params.userID,
    triggering_qa: {
      qa_id: params.questionId,
      layer: params.layer,
    },
    published_at: new Date().toISOString(),
  };
}

export function createMatchingEventRef(db: firestore.Firestore) {
  return db.collection(MATCHING_EVENT_OUTBOX_COLLECTION).doc();
}

export function queueMatchingEvent(
  transaction: firestore.Transaction,
  matchingEventRef: firestore.DocumentReference,
  payload: MatchingEventPayload,
  timestamp: firestore.Timestamp,
): void {
  transaction.set(matchingEventRef, {
    status: "pending",
    attempts: 0,
    payload: routingPayload(payload),
    userId: payload.user_id,
    questionId: payload.triggering_qa.qa_id,
    createdAt: timestamp,
    updatedAt: timestamp,
  });
  // Persist a content-free work marker atomically with the authoritative answer.
  // Keep this flag aligned with the exclusive Dataflow consumer.
  if (adaptiveRefreshEnabled()) {
    const refreshRef = matchingEventRef.firestore.collection(MATCHING_REFRESH_QUEUE_COLLECTION).doc(payload.user_id);
    transaction.set(refreshRef, {
      pending: true,
      requestId: matchingEventRef.id,
      attemptId: null,
      leaseUntil: null,
      nextRecoveryAt: timestamp,
      updatedAt: timestamp,
    }, { merge: true });
  }
}

function matchingTopic() {
  const topic = process.env[MATCHING_TOPIC_ENV];
  const project = process.env.GCLOUD_PROJECT;
  if (!project || !topic) throw new Error("Matching route is not configured.");
  const prefix = `projects/${project}/topics/`;
  const name = topic.startsWith(prefix) ? topic.slice(prefix.length) : topic;
  if (!/^[a-zA-Z][a-zA-Z0-9_.~%+-]{2,254}$/.test(name) || name.startsWith("goog")) {
    throw new Error("Invalid matching topic or project.");
  }
  return pubSub.topic(prefix + name);
}

// Old pending records can carry full answers. Construct a new object at
// both persistence and delivery boundaries, including scheduled retries.
export function routingPayload(payload: MatchingEventPayload): MatchingEventPayload {
  const { user_id, published_at, triggering_qa } = payload;
  const { qa_id, layer } = triggering_qa;
  if (payload.event_type !== "qa_answer_updated" || !isQuestionLayer(layer) ||
      typeof qa_id !== "string" || !/^[A-Za-z0-9_-]{1,128}$/.test(qa_id) ||
      typeof user_id !== "string" || !user_id || user_id.includes("/") ||
      typeof published_at !== "string" || new Date(published_at).toISOString() !== published_at) {
    throw new Error("Invalid matching event.");
  }
  return { event_type: "qa_answer_updated", user_id, published_at, triggering_qa: { qa_id, layer } };
}

export async function publishMatchingEvent(payload: MatchingEventPayload, eventId: string): Promise<void> {
  const data = routingPayload(payload);
  const { event_type, user_id, triggering_qa: { qa_id } } = data;
  await matchingTopic().publishMessage({
    data: Buffer.from(JSON.stringify(data)),
    attributes: { event_type, user_id, question_id: qa_id, event_id: eventId },
  });
}

function queuedPayload(data: firestore.DocumentData) {
  try {
    const payload = routingPayload(data.payload);
    if (payload.user_id === data.userId && payload.triggering_qa.qa_id === data.questionId) return payload;
  } catch {
    // Invalid legacy bodies may contain interview text. Never retain the exception.
  }
  return undefined;
}

type Delivery = "published" | "failed" | "dead_letter" | "skipped";

// Rewrite from an allowlist before retrying and on every delivery outcome.
// Never publish a stale sweep snapshot or replace an acknowledged or deleted row.
async function updateOutbox(
  db: firestore.Firestore, id: string, action: "published" | "failed" | "dead_letter" | "retry",
  version?: firestore.Timestamp,
): Promise<Delivery | MatchingEventPayload> {
  const ref = db.collection(MATCHING_EVENT_OUTBOX_COLLECTION).doc(id);
  return db.runTransaction(async tx => {
    const row = await tx.get(ref);
    const data = row.data();
    if (!data || !["pending", "publish_failed"].includes(data.status) ||
        (version && !row.updateTime?.isEqual(version))) return "skipped";
    const payload = queuedPayload(data);
    const updatedAt = firestore.FieldValue.serverTimestamp();
    const validAttempts = Number.isSafeInteger(data.attempts) && data.attempts >= 0;
    const validTime = data.createdAt instanceof firestore.Timestamp;
    const base = {
      updatedAt,
      ...(validTime && { createdAt: data.createdAt }),
      ...(validAttempts && { attempts: data.attempts }),
      ...(payload && { userId: payload.user_id, questionId: payload.triggering_qa.qa_id, payload }),
    };
    const invalid = !payload || !validAttempts || !validTime;
    if (invalid || action === "dead_letter" || (action === "retry" && data.attempts >= MAX_REPUBLISH_ATTEMPTS)) {
      tx.set(ref, { ...base, status: "dead_letter", deadLetteredAt: updatedAt,
        lastError: invalid ? "invalid_event" : "publish_attempts_exhausted" });
      return "dead_letter";
    }
    if (action === "published") {
      tx.set(ref, { ...base, status: "published", publishedAt: updatedAt });
      return "published";
    }
    if (action === "failed") {
      tx.set(ref, { ...base, status: "publish_failed", attempts: data.attempts + 1, lastError: "publish_failed" });
      return "failed";
    }
    tx.set(ref, { ...base, status: data.status });
    return payload;
  });
}

export function markMatchingEventPublished(db: firestore.Firestore, id: string) {
  return updateOutbox(db, id, "published");
}

export function markMatchingEventPublishFailed(db: firestore.Firestore, id: string) {
  return updateOutbox(db, id, "failed");
}

export function markMatchingEventDeadLetter(db: firestore.Firestore, id: string) {
  return updateOutbox(db, id, "dead_letter");
}

export async function publishQueuedMatchingEvent(
  db: firestore.Firestore, doc: firestore.QueryDocumentSnapshot,
): Promise<Delivery> {
  const payload = await updateOutbox(db, doc.id, "retry", doc.updateTime);
  if (typeof payload === "string") return payload;
  try {
    await publishMatchingEvent(payload, doc.id);
    await markMatchingEventPublished(db, doc.id);
    return "published";
  } catch {
    await markMatchingEventPublishFailed(db, doc.id);
    return "failed";
  }
}

/** Re-wake durable work, including work lost during a runner replacement.
 * Reserve each due record transactionally; never overwrite a newer answer's
 * request token. Failed publishes become eligible again automatically.
 */
export async function republishDueAdaptiveRefreshes(db: firestore.Firestore): Promise<void> {
  if (!adaptiveRefreshEnabled()) return;
  const topic = matchingTopic();
  const now = firestore.Timestamp.now();
  const due = await db.collection(MATCHING_REFRESH_QUEUE_COLLECTION)
    .where("nextRecoveryAt", "<=", now)
    .orderBy("nextRecoveryAt", "asc")
    .limit(MAX_REPUBLISH_BATCH_SIZE)
    .get();
  for (const doc of due.docs) {
    try {
      const reserved = await db.runTransaction(async (transaction) => {
        const current = await transaction.get(doc.ref);
        const data = current.data();
        if (!data || !(data.nextRecoveryAt instanceof firestore.Timestamp)
            || data.nextRecoveryAt.toMillis() > now.toMillis()) return false;
        transaction.update(doc.ref, {
          nextRecoveryAt: firestore.Timestamp.fromMillis(now.toMillis() + REFRESH_RECOVERY_DELAY_MS),
        });
        return true;
      });
      if (!reserved) continue;
      await topic.publishMessage({
        data: Buffer.from(JSON.stringify({ event_type: "matching_refresh_requested", user_id: doc.id })),
        attributes: { event_type: "matching_refresh_requested", user_id: doc.id },
      });
    } catch {
      logger.error("Adaptive refresh recovery publish failed");
    }
  }
}

export async function republishPendingMatchingEventsHandler(): Promise<void> {
  const db = admin.firestore();
  const snapshot = await db
    .collection(MATCHING_EVENT_OUTBOX_COLLECTION)
    .where("status", "in", ["pending", "publish_failed"])
    .orderBy("createdAt", "asc")
    .limit(MAX_REPUBLISH_BATCH_SIZE)
    .get();

  let published = 0;
  let failed = 0;
  let deadLettered = 0;
  let skipped = 0;

  for (const doc of snapshot.docs) {
    const result = await publishQueuedMatchingEvent(db, doc);
    if (result === "published") {
      published += 1;
    } else if (result === "dead_letter") {
      deadLettered += 1;
    } else if (result === "skipped") {
      skipped += 1;
    } else {
      failed += 1;
    }
  }

  await republishDueAdaptiveRefreshes(db);

  logger.info("Republished pending Marriage AI matching events", {
    scanned: snapshot.size,
    published,
    failed,
    deadLettered,
    skipped,
  });
}
