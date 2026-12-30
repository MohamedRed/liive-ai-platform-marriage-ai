import { FieldValue, Firestore, Timestamp, Transaction } from "firebase-admin/firestore";
import { logger } from "firebase-functions";

export function ownedEvidence(db: Firestore, uid: string) {
  return db.collection("MATCHING_REFRESH_EVIDENCE").doc(uid);
}

// Run before any transaction writes. Never infer vector ownership from an
// arbitrary path or replace the list of IDs registered by the vector worker.
export async function retireMatching(tx: Transaction, db: Firestore, uid: string, now: Timestamp) {
  const pointer = db.collection("MATCHING_REFRESH_ACTIVE").doc(uid);
  const active = await tx.get(pointer);
  if (active.exists) {
    const generation = active.get("generationId");
    const ledger = typeof generation === "string" && /^[a-f0-9]{32}$/.test(generation)
      ? await tx.get(db.collection("MATCHING_REFRESH_VECTOR_LEDGER").doc(generation)) : null;
    if (ledger?.get("userId") === uid && ledger.get("state") === "active" &&
        Array.isArray(ledger.get("vectorIds"))) {
      tx.update(ledger.ref, {
        state: "retired",
        cleanupAfter: Timestamp.fromMillis(now.toMillis() + 900_000),
      });
    } else {
      logger.error("Removed an active matching pointer without a valid owned ledger. Review vector retention.");
    }
    tx.delete(pointer);
    tx.set(db.collection("MATCHING_REFRESH_CONTROL").doc("catalog"),
      { revision: FieldValue.increment(1) }, { merge: true });
  }
  tx.delete(db.collection("MATCHING_REFRESH_QUEUE").doc(uid));
  tx.delete(ownedEvidence(db, uid));
}
