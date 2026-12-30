import { UserRecord } from "firebase-admin/auth";
import { Firestore, Timestamp } from "firebase-admin/firestore";
import { HttpsError } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS } from "@livve-1/database-types";
import { z } from "zod";

const namePart = z.string().trim().min(1).max(80);
const patch = z.object({
  displayName: z.string().trim().min(1).max(161).optional(),
  name: z.object({ firstName: namePart, lastName: namePart }).strict().optional(),
  "userMetadata.acceptedTerms": z.boolean().optional(),
  "userMetadata.marketingOptIn": z.boolean().optional(),
}).strict().refine((data) => Object.keys(data).length > 0);

export function profileChanges(data: unknown) {
  const parsed = patch.safeParse(data);
  if (!parsed.success) throw new HttpsError("invalid-argument", "Invalid profile fields.");
  return parsed.data;
}

// A first profile edit may race the Auth trigger. Neither path may reset answers,
// verification state, consent, safety decisions or notification preferences.
export async function initializeRegistration(
  db: Firestore,
  user: Pick<UserRecord, "uid" | "email" | "displayName">,
  changes?: ReturnType<typeof profileChanges>,
) {
  const userId = user.uid;
  const profile = db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(userId);
  const settings = db.collection(LEGACY_COLLECTIONS.USER_SETTINGS).doc(userId);
  const questions = db.collection(LEGACY_COLLECTIONS.QUESTIONS_ANSWERS).doc(userId);
  const now = Timestamp.now();
  await db.runTransaction(async (tx) => {
    const [current, preferences, answers] = await tx.getAll(profile, settings, questions);
    if (current.get("userMetadata.isDeleted") === true) {
      if (changes) throw new HttpsError("failed-precondition", "Account unavailable.");
      return;
    }
    if (!current.exists) {
      tx.create(profile, {
        userId, email: user.email ?? null, displayName: user.displayName ?? null,
        userMetadata: { acceptedTerms: false }, createdAt: now, updatedAt: now,
      });
    }
    if (changes) tx.update(profile, { ...changes, updatedAt: now });
    if (!preferences.exists) {
      tx.create(settings, {
        userId, createdAt: now, updatedAt: now,
        notification: {
          fcmToken: null, updatedAt: now.toDate().toISOString(), preferences: { enabled: false },
        },
      });
    }
    if (!answers.exists) tx.create(questions, { userId, questions: {} });
  });
}
