import { DocumentSnapshot, Firestore, Timestamp, Transaction } from "firebase-admin/firestore";
import { HttpsError } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as tables } from "@livve-1/database-types";
import { currentAdult } from "../identity-verification/freshness";
import { proofFor, subject } from "../identity-verification/store";
import { digest, validId } from "./pair-evidence";
import { isRelationshipType } from "./wali-verification";

export function ensure(value: unknown): asserts value {
  if (!value) throw new HttpsError("failed-precondition", "Wali request unavailable.");
}

export const invitations = (db: Firestore) => db.collection("WALI_INVITATIONS");
export const links = (db: Firestore) => db.collection(tables.USER_WALI_RELATION_VERIFICATIONS);

export function version(row: DocumentSnapshot) {
  const time = row.updateTime!;
  return digest(JSON.stringify([row.ref.path, time.seconds, time.nanoseconds]));
}

export async function adult(db: Firestore, tx: Transaction, uid: string, role: "userId" | "waliId") {
  ensure(validId(uid) && await subject(db, uid, tx) === role);
  const proof = await tx.get(proofFor(db, uid));
  ensure(currentAdult(proof, role));
  return version(proof);
}

export async function single(db: Firestore, tx: Transaction, uid: string) {
  const active = await tx.get(links(db).where("userId", "==", uid).where("status", "==", "verified").limit(1));
  ensure(active.empty);
}

export function unexpired(row: DocumentSnapshot) {
  const expires = row.get("expiresAt");
  return expires instanceof Timestamp && expires.toMillis() > Date.now();
}

// Only project the signed-in person's assignments. A reference identifies one
// version for one action and cannot confer access to someone else's record.
export async function assignments(db: Firestore, tx: Transaction, uid: string) {
  const role = await subject(db, uid, tx);
  const active = await tx.get(links(db).where(role, "==", uid).where("status", "==", "verified"));
  const pending = role === "userId" ? [await tx.get(invitations(db).doc(uid))] :
    (await tx.get(invitations(db).where("waliId", "==", uid))).docs;
  const rows = [];
  for (const row of active.docs) {
    const user = row.get("userId");
    const wali = row.get("waliId");
    if (validId(user) && validId(wali) && row.id === user + "_" + wali) {
      rows.push({ row, stage: "linked" as const });
    }
  }
  for (const row of pending) {
    if (!row.exists || !unexpired(row)) continue;
    const stage = !row.get("waliId") ? "invited" : row.get("responseHash") ? "answered" : "claimed";
    rows.push({ row, stage });
  }
  return rows.map(({ row, stage }) => {
    const relation = row.get("relationship");
    return { row, view: { reference: version(row), stage, relationship: isRelationshipType(relation) ? relation : null } };
  });
}
