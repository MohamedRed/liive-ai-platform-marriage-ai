import { verifiedContact } from "../users/contact";
import { getFirestore } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as collections } from "@livve-1/database-types";
import { z } from "zod";
import { isQuestionLayer, requireAuthenticatedUid } from "./request-validation";
import { verifiedParticipant } from "./interview-access";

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
  if (!z.object({}).strict().safeParse(request.data).success) {
    throw new HttpsError("invalid-argument", "No account selector is allowed.");
  }
  const db = getFirestore();
  return db.runTransaction(async tx => {
    await verifiedParticipant(tx, db, uid);
    const owner = await tx.get(db.collection(collections.QUESTIONS_ANSWERS).doc(uid));
    const questions = owner.get("questions");
    if (owner.get("userId") !== uid || !questions || typeof questions !== "object" || Array.isArray(questions)) {
      throw new HttpsError("failed-precondition", "Interview unavailable.");
    }
    const answers = [];
    for (const [questionId, value] of Object.entries(questions)) {
      const row = reviewRow.safeParse(value);
      if (!row.success || !/^[A-Za-z0-9_-]{1,128}$/.test(questionId) || questionId in Object.prototype) continue;
      answers.push({ questionId, question: row.data.question, answer: row.data.answer,
        revision: row.data.revision ?? "legacy" });
    }
    return { answers };
  }, { readOnly: true });
});
