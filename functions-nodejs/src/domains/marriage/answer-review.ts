import { verifiedContact } from "../users/contact";
import { getFirestore, Timestamp } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as collections } from "@livve-1/database-types";
import { z } from "zod";
import { isQuestionLayer, requireAuthenticatedUid } from "./request-validation";
import { requireInterview, verifiedParticipant } from "./interview-access";

const voiceFields = z.object({
  section: z.string().trim().min(1).max(80),
  confirmedAt: z.instanceof(Timestamp).optional(),
});

const reviewRow = z.object({
  question: z.string().trim().min(1),
  answer: z.string(),
  layer: z.number().refine(isQuestionLayer),
  revision: z.string().uuid().optional(),
});

export const getReviewableAnswers = onCall(async request => {
  const uid = requireAuthenticatedUid(request.auth);
  if (!verifiedContact(request.auth?.token)) {
    throw new HttpsError("permission-denied", "Sign in with a verified account.");
  }
  const input = z.object({ sessionId: z.string().uuid().optional() }).strict().safeParse(request.data);
  if (!input.success) {
    throw new HttpsError("invalid-argument", "No account selector is allowed.");
  }
  const db = getFirestore();
  return db.runTransaction(async tx => {
    const identitySession = await verifiedParticipant(tx, db, uid);
    const { sessionId } = input.data;
    if (sessionId) await requireInterview(tx, db, uid, identitySession, sessionId);
    const owner = await tx.get(db.collection(collections.QUESTIONS_ANSWERS).doc(uid));
    const questions = owner.get("questions");
    if (owner.get("userId") !== uid || !questions || typeof questions !== "object" || Array.isArray(questions)) {
      throw new HttpsError("failed-precondition", "Interview unavailable.");
    }
    const answers = [];
    const history = [];
    let full = false;
    for (const [questionId, value] of Object.entries(questions)) {
      const row = reviewRow.safeParse(value);
      if (!row.success || !/^[A-Za-z0-9_-]{1,128}$/.test(questionId) || questionId in Object.prototype) continue;
      const { question, answer, revision } = row.data;
      const voice = sessionId && voiceFields.safeParse(value);
      const section = voice && voice.success ? voice.data.section : undefined;
      answers.push({ questionId, question, answer, revision: revision ?? "legacy", ...(section && { section }) });
      if (!full && voice && voice.success && voice.data.confirmedAt && revision) {
        const entry = { id: questionId, question, answer, section };
        if (Buffer.byteLength(JSON.stringify([...history, entry])) > 14000) full = true;
        else history.push(entry);
      }
    }
    return sessionId ? { answers, profile: JSON.stringify(history) } : { answers };
  }, { readOnly: true });
});
