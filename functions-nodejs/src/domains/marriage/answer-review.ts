import { verifiedContact } from "../users/contact";
import { getFirestore } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { reviewableRows } from "./account-handlers";
import { z } from "zod";
import { requireAuthenticatedUid } from "./request-validation";
import { requireInterview, verifiedParticipant } from "./interview-access";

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
    const answers = [];
    const history = [];
    let full = false;
    for (const row of await reviewableRows(tx, db, uid)) {
      const { questionId, question, answer, revision } = row;
      const section = sessionId && row.section;
      answers.push({ questionId, question, answer, revision: revision ?? "legacy", ...(section && { section }) });
      if (!full && section && row.confirmedAt && revision) {
        const entry = { id: questionId, question, answer, section };
        if (Buffer.byteLength(JSON.stringify([...history, entry])) > 14000) full = true;
        else history.push(entry);
      }
    }
    return sessionId ? { answers, profile: JSON.stringify(history) } : { answers };
  }, { readOnly: true });
});
