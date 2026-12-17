import { randomUUID } from "node:crypto";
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
  const queue = db.collection("MATCHING_REFRESH_QUEUE").doc(uid);
  const requestId = randomUUID();
  await db.runTransaction(async (tx) => {
    const current = await tx.get(profile);
    if (!current.exists) throw new HttpsError("failed-precondition", "Profile unavailable.");
    const matching = current.get("matching");
    if (matching?.enabled === enabled && matching.consentVersion === version) return;
    const now = Timestamp.now();
    tx.update(profile, {
      "matching.enabled": enabled,
      "matching.consentVersion": version,
      "matching.changedAt": now,
      updatedAt: now,
    });
    // Fence any in-flight claim immediately, including withdrawal. This is the
    // same durable work queue polled by the active adaptive consumer.
    tx.set(queue, {
      pending: true, requestId, attemptId: null, leaseUntil: null,
      nextRecoveryAt: now, updatedAt: now,
    }, { merge: true });
  });
  return { enabled };
}

export const setNetworkParticipation = onCall(async ({ auth, data }) => {
  if (!auth?.uid || auth.token.firebase?.sign_in_provider === "anonymous") {
    throw new HttpsError("unauthenticated", "Sign in to change participation.");
  }
  return saveParticipation(getFirestore(), auth.uid, data);
});
