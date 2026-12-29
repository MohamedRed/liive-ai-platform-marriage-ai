import { randomUUID } from "node:crypto";
import { Firestore, getFirestore, Timestamp, Transaction } from "firebase-admin/firestore";
import { CallableRequest, HttpsError, onCall } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS } from "@livve-1/database-types";
import { z } from "zod";
import { requestRefresh } from "./refresh";

const version = "unified-network-v1";
const choice = z.discriminatedUnion("enabled", [
  z.object({
    enabled: z.literal(true), consentVersion: z.literal(version), expectedRevision: z.string().uuid().nullable(),
  }).strict(),
  z.object({ enabled: z.literal(false) }).strict(),
]);

function owner(auth: CallableRequest["auth"]) {
  if (!auth?.uid || auth.token.firebase?.sign_in_provider === "anonymous") {
    throw new HttpsError("unauthenticated", "Sign in to manage participation.");
  }
  return auth.uid;
}

async function participant(tx: Transaction, db: Firestore, uid: string, withdrawing = false) {
  const profile = db.collection(LEGACY_COLLECTIONS.USER_INFO).doc(uid);
  const [current, wali] = await tx.getAll(profile, db.collection(LEGACY_COLLECTIONS.WALI_INFO).doc(uid));
  if (current.get("userId") !== uid || current.get("userMetadata.isDeleted") === true ||
      (!withdrawing && wali.exists)) {
    throw new HttpsError("failed-precondition", "Profile unavailable.");
  }
  const matching = current.get("matching");
  const revision: string | null = matching?.revision ?? null;
  const currentVersion = matching?.consentVersion === version;
  return { profile, revision, enabled: currentVersion && matching?.enabled === true,
    withdrawn: currentVersion && matching?.enabled === false };
}

export const getNetworkParticipation = onCall(async ({ auth, data }) => {
  const uid = owner(auth);
  if (!z.object({}).strict().safeParse(data).success) {
    throw new HttpsError("invalid-argument", "No account selector is allowed.");
  }
  const db = getFirestore();
  return db.runTransaction(async tx => {
    const { enabled, revision } = await participant(tx, db, uid);
    return { enabled, revision };
  }, { readOnly: true });
});

export async function saveParticipation(db: Firestore, uid: string, data: unknown) {
  const result = choice.safeParse(data);
  if (!result.success) throw new HttpsError("invalid-argument", "Invalid participation choice.");
  const input = result.data;
  const { enabled } = input;
  return db.runTransaction(async tx => {
    const current = await participant(tx, db, uid, !enabled);
    if (enabled ? current.enabled : current.withdrawn) return { enabled, revision: current.revision };
    if (input.enabled && current.revision !== input.expectedRevision) {
      throw new HttpsError("aborted", "Participation changed. Review the current choice.");
    }
    const now = Timestamp.now();
    const revision = randomUUID();
    tx.update(current.profile, {
      "matching.enabled": enabled,
      "matching.consentVersion": version,
      "matching.changedAt": now,
      "matching.revision": revision,
      updatedAt: now,
    });
    requestRefresh(tx, db, uid, now);
    return { enabled, revision };
  });
}

export const setNetworkParticipation = onCall(async ({ auth, data }) => {
  const uid = owner(auth);
  return saveParticipation(getFirestore(), uid, data);
});
