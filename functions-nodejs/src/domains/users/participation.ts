import { requestRefresh } from "./refresh";
import { Firestore, getFirestore, Timestamp } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS } from "@livve-1/database-types";
import { z } from "zod";

const version = "unified-network-v1";
const choice = z.discriminatedUnion("enabled", [
  z.object({ enabled: z.literal(true), consentVersion: z.literal(version) }).strict(),
  z.object({ enabled: z.literal(false) }).strict(),
]);

export async function saveParticipation(db: Firestore, uid: string, data: unknown) {
  const result = choice.safeParse(data);
  if (!result.success) throw new HttpsError("invalid-argument", "Invalid participation choice.");
  const { enabled } = result.data;
  const profile = db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(uid);
  await db.runTransaction(async (tx) => {
    const [current, wali] = await tx.getAll(profile, db.collection(LEGACY_COLLECTIONS.WALI_INFO).doc(uid));
    if (current.get("userId") !== uid || current.get("userMetadata.isDeleted") === true || (enabled && wali.exists)) throw new HttpsError("failed-precondition", "Profile unavailable.");
    const matching = current.get("matching");
    if (matching?.enabled === enabled && matching.consentVersion === version) return;
    const now = Timestamp.now();
    tx.update(profile, {
      "matching.enabled": enabled,
      "matching.consentVersion": version,
      "matching.changedAt": now,
      updatedAt: now,
    });
    requestRefresh(tx, db, uid, now);
  });
  return { enabled };
}

export const setNetworkParticipation = onCall(async ({ auth, data }) => {
  if (!auth?.uid || auth.token.firebase?.sign_in_provider === "anonymous") {
    throw new HttpsError("unauthenticated", "Sign in to change participation.");
  }
  return saveParticipation(getFirestore(), auth.uid, data);
});
