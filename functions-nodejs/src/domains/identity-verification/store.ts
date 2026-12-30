import { DocumentSnapshot, Firestore, Timestamp, Transaction } from "firebase-admin/firestore";
import { HttpsError } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as collections } from "@livve-1/database-types";
import { requestRefresh } from "../users/refresh";
import { expiresAt, isBound } from "./freshness";
import { decision, environment, policy, Role } from "./evidence";

export const proofFor = (db: Firestore, uid: string) =>
  db.collection(collections.IDENTITY_VERIFICATIONS).doc(uid);
export const ownerFor = (db: Firestore, sessionId: string) =>
  db.collection("ID_SESSION_OWNERS").doc(sessionId);

function subjectRefs(db: Firestore, uid: string) {
  return [db.collection(collections.USER_INFO).doc(uid), db.collection(collections.WALI_INFO).doc(uid)] as const;
}

export async function subject(db: Firestore, uid: string, tx?: Transaction): Promise<Role> {
  const [account, guardian] = await (tx ?? db).getAll(...subjectRefs(db, uid));
  return roleOf(uid, account, guardian);
}

function roleOf(uid: string, account: DocumentSnapshot, guardian: DocumentSnapshot): Role {
  if (account.get("userMetadata.isDeleted") === true || guardian.get("userMetadata.isDeleted") === true) {
    throw new HttpsError("failed-precondition", "Account unavailable.");
  }
  if (account.get("userId") !== uid || (guardian.exists && guardian.get("waliId") !== uid)) {
    throw new HttpsError("failed-precondition", "Identity subject unavailable.");
  }
  return guardian.exists ? "waliId" : "userId";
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

type Result = ReturnType<typeof decision>;

// A provider request happens outside Firestore. Never commit its response over
// a newer session, redaction, or a concurrent result for the same session.
export async function persist(
  db: Firestore, before: DocumentSnapshot, role: Role, sessionId: string,
  result: Result, action: "create" | "resume" | "event",
) {
  const uid = before.id;
  const creating = action === "create";
  const interactive = action !== "event";
  const checkSubject = interactive || result.status === "verified";
  const binding = ownerFor(db, sessionId);
  await db.runTransaction(async tx => {
    const [current, account, guardian, owner] = await tx.getAll(
      before.ref, ...(checkSubject ? subjectRefs(db, uid) : []), ...(interactive ? [binding] : []),
    );
    const same = isBound(current, role) && current.get("sessionId") === sessionId;
    const duplicate = same && current.get("status") === result.status;
    if (!interactive && (!same || duplicate || current.get("status") === "redacted")) return;
    if (checkSubject && roleOf(uid, account, guardian) !== role) {
      throw new HttpsError("aborted", "Identity subject changed.");
    }
    // A delayed resume and an idempotent create can release only a still-bound, open link.
    if (interactive && (!creating || same)) {
      if (!same || owner.get("uid") !== uid || owner.get("role") !== role ||
          current.get("status") !== "requires_input") {
        throw new HttpsError("aborted", "Verification changed. Retry with current state.");
      }
      if (creating && duplicate) return;
    }
    if (current.exists !== before.exists ||
        (current.exists && !current.updateTime!.isEqual(before.updateTime!))) {
      throw new HttpsError("aborted", "Verification changed. Retry with current state.");
    }
    if (duplicate) return;
    const now = Timestamp.now();
    if (result.status === "verified" || current.get("status") === "verified") {
      await wakeParticipants(db, tx, uid, role, now);
    }
    if (creating) {
      const previous = current.get("sessionId");
      if (isBound(current, role) && previous !== sessionId) tx.delete(ownerFor(db, previous));
      tx.create(binding, { uid, role });
    }
    if (result.status === "redacted") tx.delete(binding);
    const previousAttempts = current.get("verificationMetadata.attempts");
    const attempts = Number.isSafeInteger(previousAttempts) && previousAttempts >= 0 ? previousAttempts : 0;
    tx.set(current.ref, {
      [role]: uid, provider: "stripe", policy, environment, sessionId, ...result,
      verificationMetadata: { attempts: attempts + Number(creating) },
      createdAt: creating ? now : current.get("createdAt"), updatedAt: now,
    });
    tx.set(db.collection("IDENTITY_STATUS").doc(uid), {
      status: result.status, role,
      ...(result.status === "verified" && { validUntil: expiresAt(result.ageProof.checkedAt) }),
    });
  });
}
