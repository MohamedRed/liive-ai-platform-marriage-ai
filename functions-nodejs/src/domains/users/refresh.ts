import { randomUUID } from "node:crypto";
import { Firestore, Timestamp, Transaction } from "firebase-admin/firestore";

// Invalidate in-flight claims in the same commit as the eligibility change.
export function requestRefresh(tx: Transaction, db: Firestore, uid: string, now: Timestamp) {
  tx.set(db.collection("MATCHING_REFRESH_QUEUE").doc(uid), {
    pending: true, requestId: randomUUID(), attemptId: null, leaseUntil: null,
    nextRecoveryAt: now, updatedAt: now,
  }, { merge: true });
}
