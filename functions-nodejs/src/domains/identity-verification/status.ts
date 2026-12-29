import { getFirestore } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { z } from "zod";
import { verifiedContact } from "../users/contact";
import { currentAdult, isBound } from "./freshness";
import { proofFor, subject } from "./store";

const progress = z.enum(["requires_input", "processing", "underage", "incomplete", "redacted", "canceled"]);

export const getIdentityStatus = onCall(async ({ auth, data }) => {
  if (!auth?.uid || auth.token.firebase?.sign_in_provider === "anonymous") {
    throw new HttpsError("unauthenticated", "Sign in to check identity status.");
  }
  if (!z.object({}).strict().safeParse(data).success) {
    throw new HttpsError("invalid-argument", "No account selector is allowed.");
  }
  if (!verifiedContact(auth.token)) return { status: "verify_contact" };
  const db = getFirestore();
  return db.runTransaction(async tx => {
    const role = await subject(db, auth.uid, tx);
    const record = await tx.get(proofFor(db, auth.uid));
    if (!record.exists || !isBound(record, role)) return { status: "start" };
    if (record.get("status") === "verified") {
      return { status: currentAdult(record, role) ? "verified" : "expired" };
    }
    const parsed = progress.safeParse(record.get("status"));
    if (!parsed.success) throw new HttpsError("failed-precondition", "Identity status unavailable.");
    return { status: parsed.data };
  }, { readOnly: true });
});
