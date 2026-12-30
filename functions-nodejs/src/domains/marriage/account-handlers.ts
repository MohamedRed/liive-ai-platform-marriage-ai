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

const sectionName = z.string().trim().min(1).max(80);
const confirmation = z.object({
  source: z.enum(["voice", "profile"]),
  confirmedAt: z.instanceof(Timestamp),
});

export async function reviewableRows(tx: Transaction, db: Firestore, uid: string) {
  const owner = await tx.get(db.collection(collections.QUESTIONS_ANSWERS).doc(uid));
  const questions = owner.get("questions");
  if (owner.get("userId") !== uid || !questions || typeof questions !== "object" || Array.isArray(questions)) {
    throw new HttpsError("failed-precondition", "Interview unavailable.");
  }
  return validatedAnswers(questions);
}

export function validatedAnswers(questions: Record<string, unknown>) {
  return Object.entries(questions).flatMap(([questionId, value]) => {
    const row = reviewRow.safeParse(value);
    if (!row.success || !/^[A-Za-z0-9_-]{1,128}$/.test(questionId) || questionId in Object.prototype) return [];
    const section = sectionName.safeParse(value && typeof value === "object" && "section" in value && value.section);
    const createdAt = value && typeof value === "object" && "createdAt" in value ? value.createdAt : undefined;
    const confirmed = !!row.data.revision && !!row.data.answer.trim() && row.data.answer.length <= 2000 &&
      confirmation.safeParse(value).success;
    return [{
      questionId, ...row.data, confirmed, ...(section.success && { section: section.data }),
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
