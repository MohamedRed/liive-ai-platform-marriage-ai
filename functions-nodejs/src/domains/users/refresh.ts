import { LEGACY_COLLECTIONS as tables } from "@livve-1/database-types";
import { randomUUID } from "node:crypto";
import { Firestore, Timestamp, Transaction } from "firebase-admin/firestore";

// Invalidate in-flight claims in the same commit as the eligibility change.
export function requestRefresh(tx: Transaction, db: Firestore, uid: string, now: Timestamp) {
  tx.set(db.collection("MATCHING_REFRESH_QUEUE").doc(uid), {
    pending: true, requestId: randomUUID(), attemptId: null, leaseUntil: null,
    nextRecoveryAt: now, updatedAt: now,
  }, { merge: true });
}

// A wali can unlink after a participant's account was closed but before
// cleanup reached that link. Reserve work only for surviving owners.
export async function refreshLinkedParticipants(
  tx: Transaction, db: Firestore, participants: string[], now: Timestamp,
) {
  if (!participants.length) return;
  const profiles = await tx.getAll(...participants.map(id => db.collection(tables.USER_INFO).doc(id)),
    { fieldMask: ["userId", "userMetadata.isDeleted"] });
  for (const profile of profiles) {
    if (profile.get("userId") === profile.id && profile.get("userMetadata.isDeleted") !== true) {
      requestRefresh(tx, db, profile.id, now);
    }
  }
}
