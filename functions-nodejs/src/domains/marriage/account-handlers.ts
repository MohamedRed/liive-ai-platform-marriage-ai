import { getFirestore, Timestamp, Transaction, Firestore } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as collections } from "@livve-1/database-types";
import { z } from "zod";
import { verifiedContact } from "../users/contact";
import { verifiedParticipant } from "./interview-access";
import { isQuestionLayer, requireAuthenticatedUid } from "./request-validation";

const reviewRow = z.object({
  question: z.string().trim().min(1),
  answer: z.string(),
  layer: z.number().refine(isQuestionLayer),
  revision: z.string().uuid().optional(),
});

const voiceFields = z.object({
  section: z.string().trim().min(1).max(80),
  confirmedAt: z.instanceof(Timestamp).optional(),
});

export async function reviewableRows(tx: Transaction, db: Firestore, uid: string) {
  const owner = await tx.get(db.collection(collections.QUESTIONS_ANSWERS).doc(uid));
  const questions = owner.get("questions");
  if (owner.get("userId") !== uid || !questions || typeof questions !== "object" || Array.isArray(questions)) {
    throw new HttpsError("failed-precondition", "Interview unavailable.");
  }
  return Object.entries(questions).flatMap(([questionId, value]) => {
    const row = reviewRow.safeParse(value);
    if (!row.success || !/^[A-Za-z0-9_-]{1,128}$/.test(questionId) || questionId in Object.prototype) return [];
    const voice = voiceFields.safeParse(value);
    const createdAt = value && typeof value === "object" && "createdAt" in value ? value.createdAt : undefined;
    return [{
      questionId, ...row.data, ...(voice.success && voice.data),
      ...(createdAt instanceof Timestamp && { createdAt: { seconds: createdAt.seconds } }),
    }];
  });
}

export const getUserQA = onCall(async request => {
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
    const rows = await reviewableRows(tx, db, uid);
    const questions = Object.fromEntries(rows.map(({ questionId, question, answer, revision, section, createdAt }) =>
      [questionId, {
        question, answer, revision: revision ?? "legacy",
        ...(section && { section }), ...(createdAt && { createdAt }),
      }]));
    return { userId: uid, questions };
  }, { readOnly: true });
});
