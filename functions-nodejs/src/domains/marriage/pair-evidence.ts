import { createHash } from "node:crypto";
import { DocumentSnapshot, Firestore, Transaction } from "firebase-admin/firestore";
import { HttpsError } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as collections } from "@livve-1/database-types";
import { currentAdult } from "../identity-verification/freshness";
import { proofFor } from "../identity-verification/store";

export const digest = (value: string) => createHash("sha256").update(value).digest("hex");
export const decisions = "MATCH_DECISIONS";
export const unavailable = () => new HttpsError("failed-precondition", "Introduction unavailable.");

export function validId(value: unknown): value is string {
  return typeof value === "string" && !!value && value.length <= 128 && value.trim() === value &&
    !value.includes("/") && value !== "." && value !== "..";
}

export function pairRef(db: Firestore, a: string, b: string) {
  if (!validId(a) || !validId(b) || a === b) throw unavailable();
  return db.collection(decisions).doc(digest(JSON.stringify([a, b].sort())));
}

// Match the Python snapshot contract exactly. Firestore records microsecond
// precision, which Date.toISOString alone would truncate to milliseconds.
function version(doc: DocumentSnapshot) {
  const update = doc.updateTime;
  if (!update) return null;
  const date = new Date(update.seconds * 1000).toISOString().slice(0, 19);
  const micros = Math.floor(update.nanoseconds / 1000);
  return date + (micros ? "." + String(micros).padStart(6, "0") : "") + "+00:00";
}

export type Member = { uid: string; wali: string; stamp: string; excluded: string[] };

export async function member(db: Firestore, tx: Transaction, uid: string): Promise<Member | null> {
  if (!validId(uid) || process.env.JM_IDENTITY_ENVIRONMENT !== "sandbox") return null;
  const [qa, profile, identity, exclusions, conflictingRole] = await tx.getAll(
    db.collection(collections.QUESTIONS_ANSWERS).doc(uid),
    db.collection(collections.USER_INFO).doc(uid), proofFor(db, uid),
    db.collection("MATCH_EXCLUSIONS").doc(uid), db.collection(collections.WALI_INFO).doc(uid),
  );
  const excluded = exclusions.exists ? exclusions.get("excluded") : [];
  if (conflictingRole.exists || !Array.isArray(excluded) || !excluded.every(validId) || qa.get("userId") !== uid ||
      profile.get("userId") !== uid || profile.get("matching.enabled") !== true ||
      profile.get("matching.consentVersion") !== "unified-network-v1" ||
      profile.get("matching.paused") === true || profile.get("userMetadata.isDeleted") === true) return null;
  const relations = await tx.get(db.collection(collections.USER_WALI_RELATION_VERIFICATIONS)
    .where("userId", "==", uid).where("status", "==", "verified").limit(2));
  if (relations.size !== 1) return null;
  const relation = relations.docs[0];
  const wali = relation.get("waliId");
  if (!validId(wali) || wali === uid || relation.id !== uid + "_" + wali) return null;
  const [guardian, account, guardianProfile] = await tx.getAll(
    proofFor(db, wali), db.collection(collections.WALI_INFO).doc(wali), db.collection(collections.USER_INFO).doc(wali),
  );
  const now = Date.now();
  if (guardianProfile.get("userMetadata.isDeleted") === true || account.get("waliId") !== wali || account.get("userMetadata.isDeleted") === true ||
      !currentAdult(identity, "userId", now) || !currentAdult(guardian, "waliId", now)) return null;
  const firstDay = Math.floor(identity.get("ageProof.checkedAt").toMillis() / 86400000);
  const clock = firstDay === Math.floor(now / 86400000) ? "age-v1:1:0:1" : "age-v1:1:1:1";
  const versions = [version(qa), version(profile), version(identity), digest(relation.id),
    version(relation), version(guardian), clock, version(account), version(guardianProfile), "confirmed-v1"];
  return { uid, wali, excluded, stamp: digest(JSON.stringify([uid, versions])) };
}

export function pairVersion(a: Member, b: Member) {
  if (new Set([a.uid, a.wali, b.uid, b.wali]).size !== 4 ||
      a.excluded.includes(b.uid) || b.excluded.includes(a.uid)) return null;
  return digest(JSON.stringify([a.stamp, b.stamp].sort()));
}

export async function currentPair(db: Firestore, tx: Transaction, uid: string, other: string) {
  const ref = pairRef(db, uid, other);
  const [a, b, snapshot] = await Promise.all([member(db, tx, uid), member(db, tx, other), tx.get(ref)]);
  if (!a || !b || snapshot.get("closed")) throw unavailable();
  const revision = pairVersion(a, b);
  if (!revision) throw unavailable();
  const decision = snapshot.get("revision") === revision ? snapshot.data() : undefined;
  return { a, b, revision, decision, ref };
}

export function mutual(pair: Awaited<ReturnType<typeof currentPair>>) {
  return pair.decision?.acceptedBy?.includes(pair.a.uid) === true &&
    pair.decision?.acceptedBy?.includes(pair.b.uid) === true;
}

export async function approvedPair(db: Firestore, tx: Transaction, uid: string, other: string) {
  const pair = await currentPair(db, tx, uid, other);
  if (!mutual(pair) || !pair.decision?.approvedBy?.includes(pair.a.wali) ||
      !pair.decision?.approvedBy?.includes(pair.b.wali)) throw unavailable();
  return pair;
}
