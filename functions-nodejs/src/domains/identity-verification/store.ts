import { DocumentSnapshot, Firestore, Timestamp, Transaction } from "firebase-admin/firestore";
import { HttpsError } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as collections } from "@livve-1/database-types";
import { requestRefresh } from "../users/refresh";
import { decision, environment, policy, Role } from "./evidence";

export const proofFor = (db: Firestore, uid: string) =>
  db.collection(collections.IDENTITY_VERIFICATIONS).doc(uid);
export const ownerFor = (db: Firestore, sessionId: string) =>
  db.collection("ID_SESSION_OWNERS").doc(sessionId);

export async function subject(db: Firestore, uid: string, tx?: Transaction): Promise<Role> {
  const profile = db.collection(collections.USER_INFO).doc(uid);
  const wali = db.collection(collections.WALI_INFO).doc(uid);
  const [account, guardian] = tx ? await tx.getAll(profile, wali) : await db.getAll(profile, wali);
  if (account.get("userMetadata.isDeleted") === true || guardian.get("userMetadata.isDeleted") === true) {
    throw new HttpsError("failed-precondition", "Account unavailable.");
  }
  if (guardian.exists && guardian.get("waliId") === uid) return "waliId";
  if (guardian.exists || account.get("userId") !== uid) {
    throw new HttpsError("failed-precondition", "Identity subject unavailable.");
  }
  return "userId";
}

async function wakeParticipants(db: Firestore, tx: Transaction, uid: string, role: Role, now: Timestamp) {
  const users = new Set<string>();
  if (role === "userId") users.add(uid);
  else {
    const relations = await tx.get(db.collection(collections.USER_WALI_RELATION_VERIFICATIONS)
      .where("waliId", "==", uid));
    for (const row of relations.docs) {
      const user = row.get("userId");
      if (typeof user === "string" && user && !user.includes("/") && row.id === user + "_" + uid &&
          row.get("status") === "verified") users.add(user);
    }
  }
  if (!users.size) return;
  const profiles = await tx.getAll(...Array.from(users, id => db.collection(collections.USER_INFO).doc(id)));
  for (const profile of profiles) {
    if (profile.get("matching.enabled") === true) requestRefresh(tx, db, profile.id, now);
  }
}

export function isBound(doc: DocumentSnapshot, role: Role) {
  return doc.get("policy") === policy && doc.get("environment") === environment &&
    doc.get("provider") === "stripe" && doc.get(role) === doc.id;
}

type Result = ReturnType<typeof decision>;

// A provider request happens outside Firestore. Never commit its response over
// a newer session, redaction, or a concurrent result for the same session.
export async function persist(
  db: Firestore, before: DocumentSnapshot, role: Role, sessionId: string,
  result: Result, creating = false,
) {
  const uid = before.id;
  await db.runTransaction(async tx => {
    const current = await tx.get(before.ref);
    const same = isBound(current, role) && current.get("sessionId") === sessionId;
    if (same && (current.get("status") === result.status || current.get("status") === "redacted")) return;
    if (!creating && !same) return;
    if (current.exists !== before.exists ||
        (current.exists && !current.updateTime!.isEqual(before.updateTime!))) {
      throw new HttpsError("aborted", "Verification changed. Retry with current state.");
    }
    if ((creating || result.status === "verified") && await subject(db, uid, tx) !== role) {
      throw new HttpsError("aborted", "Identity subject changed.");
    }
    const now = Timestamp.now();
    if (result.status === "verified" || current.get("status") === "verified") {
      await wakeParticipants(db, tx, uid, role, now);
    }
    if (creating) {
      const previous = current.get("sessionId");
      if (isBound(current, role) && previous !== sessionId) tx.delete(ownerFor(db, previous));
      tx.create(ownerFor(db, sessionId), { uid, role });
    }
    if (result.status === "redacted") tx.delete(ownerFor(db, sessionId));
    const previousAttempts = current.get("verificationMetadata.attempts");
    const attempts = Number.isSafeInteger(previousAttempts) && previousAttempts >= 0 ? previousAttempts : 0;
    tx.set(current.ref, {
      [role]: uid, provider: "stripe", policy, environment, sessionId, ...result,
      verificationMetadata: { attempts: attempts + Number(creating) },
      createdAt: creating ? now : current.get("createdAt"), updatedAt: now,
    });
    tx.set(db.collection("IDENTITY_STATUS").doc(uid), { status: result.status, role });
  });
}
