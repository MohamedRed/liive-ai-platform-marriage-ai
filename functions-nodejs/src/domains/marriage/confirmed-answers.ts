import { verifiedContact } from "../users/contact";
import { createHash } from "node:crypto";
import { getFirestore, Timestamp, Firestore } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as collections, QuestionLayer } from "@livve-1/database-types";
import { z } from "zod";
import { requireAuthenticatedUid, isQuestionLayer } from "./request-validation";
import { sessionFor, verifiedParticipant } from "./interview-access";
import {
  buildMatchingEventPayload, createMatchingEventRef, markMatchingEventPublished,
  markMatchingEventPublishFailed, publishMatchingEvent, queueMatchingEvent,
} from "./matching-events";

const common = {
  confirmed: z.literal(true),
  requestId: z.string().uuid(),
  questionId: z.string().regex(/^[A-Za-z0-9_-]{1,128}$/).refine(id => !(id in Object.prototype)),
  answer: z.string().trim().min(1).max(2000),
  expectedRevision: z.union([z.string().uuid(), z.literal("legacy"), z.null()]),
};
const confirmation = z.discriminatedUnion("source", [
  z.object({
    ...common, source: z.literal("voice"), sessionId: z.string().uuid(),
    section: z.string().trim().min(1).max(80), question: z.string().trim().min(1).max(500),
  }).strict(),
  z.object({ ...common, source: z.literal("profile") }).strict(),
]);

export function parseConfirmation(data: unknown) {
  const input = confirmation.safeParse(data);
  if (!input.success) throw new HttpsError("invalid-argument", "Confirm one complete answer.");
  return input.data;
}

function questionId(text: string) {
  const normalized = text.normalize("NFC").trim().replace(/\s+/gu, " ").toLowerCase();
  return "L3_" + createHash("sha256").update(normalized).digest("hex");
}

export async function saveConfirmedAnswer(db: Firestore, uid: string, data: unknown) {
  const input = parseConfirmation(data);
  const { questionId: id, answer, requestId } = input;
  const qa = db.collection(collections.QUESTIONS_ANSWERS).doc(uid);
  const receipt = db.collection(collections.QA_EDIT_LOGS).doc(requestId);
  const matchingEventRef = createMatchingEventRef(db);
  const result = await db.runTransaction(async transaction => {
    const identitySession = await verifiedParticipant(transaction, db, uid);
    const [snapshot, previous] = await transaction.getAll(qa, receipt);
    if (!snapshot.exists || snapshot.get("userId") !== uid) {
      throw new HttpsError("failed-precondition", "Profile unavailable.");
    }
    if (input.source === "voice") {
      const session = await transaction.get(sessionFor(db, uid));
      const expiry = session.get("expiresAt");
      if (session.get("sessionId") !== input.sessionId || session.get("identitySession") !== identitySession ||
          !(expiry instanceof Timestamp) || expiry.toMillis() <= Date.now()) {
        throw new HttpsError("failed-precondition", "Interview expired.");
      }
    }
    const rows = snapshot.get("questions");
    const current = rows?.[id];
    if (previous.exists) {
      if (previous.get("userId") === uid && previous.get("questionId") === id &&
          previous.get("source") === input.source && previous.get("previousRevision") === input.expectedRevision &&
          current?.revision === requestId && current.answer === answer &&
          (input.source !== "voice" || (input.question === current.question && input.section === current.section))) {
        return { duplicate: true as const, eventId: previous.get("matchingEventId") as string };
      }
      throw new HttpsError("already-exists", "Review no longer current.");
    }
    const revision = current ? current.revision ?? "legacy" : null;
    if (revision !== input.expectedRevision || (!current && input.source === "profile")) {
      throw new HttpsError("aborted", "Answer changed. Review the latest version.");
    }
    if (input.source === "voice" && (current
      ? current.question !== input.question || current.section !== input.section
      : id !== questionId(input.question))) {
      throw new HttpsError("invalid-argument", "Question changed.");
    }
    const question = current ? current.question : input.source === "voice" && input.question;
    const section = current ? current.section : input.source === "voice" && input.section;
    const layer = current ? current.layer : QuestionLayer.LAYER_3_GENERAL;
    if (typeof question !== "string" || !question || !isQuestionLayer(layer)) {
      throw new HttpsError("failed-precondition", "Invalid question.");
    }
    const now = Timestamp.now();
    const payload = buildMatchingEventPayload({
      userID: uid, questionId: id, layer,
    });
    transaction.update(qa, {
      ["questions." + id]: {
        ...current, question, answer, layer, ...(section ? { section } : {}),
        revision: requestId, confirmedAt: now, source: input.source,
        createdAt: current?.createdAt ?? now, updatedAt: now,
      },
      updatedAt: now,
    });
    transaction.create(receipt, {
      userId: uid, questionId: id, source: input.source, createdAt: now,
      previousRevision: revision, matchingEventId: matchingEventRef.id,
    });
    queueMatchingEvent(transaction, matchingEventRef, payload, now);
    return { duplicate: false as const, eventId: matchingEventRef.id, payload };
  });
  if (!result.duplicate) {
    try {
      await publishMatchingEvent(result.payload, result.eventId);
      await markMatchingEventPublished(db, result.eventId);
    } catch {
      await markMatchingEventPublishFailed(db, result.eventId);
    }
  }
  return { success: true, revision: requestId, matchingEventId: result.eventId };
}

export const updateUserAnswers = onCall(async request => {
  const uid = requireAuthenticatedUid(request.auth);
  if (!verifiedContact(request.auth?.token)) {
    throw new HttpsError("permission-denied", "Sign in with a verified account.");
  }
  return saveConfirmedAnswer(getFirestore(), uid, request.data);
});
