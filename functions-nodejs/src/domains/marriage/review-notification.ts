import { DocumentReference, DocumentSnapshot, Firestore, QueryDocumentSnapshot, Timestamp } from "firebase-admin/firestore";
import { HttpsError } from "firebase-functions/v2/https";
import { currentPair, mutual } from "./pair-evidence";

// Claim exactly the version read by the scheduler. A crashed worker leaves a
// bounded lease, and an old snapshot cannot send again or overwrite a receipt.
export async function claimNotification(doc: QueryDocumentSnapshot) {
  const data = doc.data();
  if (!["pending", "delivery_failed"].includes(data.status) ||
      (data.leaseUntil instanceof Timestamp && data.leaseUntil.toMillis() > Date.now())) return null;
  try {
    const result = await doc.ref.update({
      leaseUntil: Timestamp.fromMillis(Date.now() + 120_000),
    }, { lastUpdateTime: doc.updateTime });
    return result.writeTime;
  } catch (error) {
    if ([5, 9].includes((error as { code: number }).code)) return null;
    throw error;
  }
}

export async function reviewPending(db: Firestore, ref: DocumentReference, lease: Timestamp,
  event: { userId: string; matchedUserId: string; waliId: string; revision: string }, settings: DocumentSnapshot,
  token: string) {
  try {
    return await db.runTransaction(async tx => {
      const [doc, current] = await tx.getAll(ref, settings.ref);
      if (!settings.updateTime || !current.updateTime?.isEqual(settings.updateTime)) return false;
      if (!["pending", "delivery_failed"].includes(doc.get("status")) ||
          !doc.updateTime?.isEqual(lease) || doc.get("leaseUntil").toMillis() <= Date.now() ||
          doc.get("revision") !== event.revision) return false;
      // Registration cannot establish that historical or reassigned devices are unique at send time.
      const owners = await tx.get(settings.ref.parent.where("notification.fcmToken", "==", token).select().limit(2));
      if (owners.size !== 1 || owners.docs[0].id !== event.waliId) return false;
      const pair = await currentPair(db, tx, event.userId, event.matchedUserId);
      return pair.revision === event.revision && pair.a.wali === event.waliId && mutual(pair) &&
        pair.decision?.notify.includes(event.userId) === true &&
        pair.decision?.approvedBy.includes(event.waliId) === false;
    }, { readOnly: true });
  } catch (error) {
    if (error instanceof HttpsError && error.code === "failed-precondition") return false;
    throw error;
  }
}
