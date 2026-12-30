import { inactive, unavailableForMatching } from "./profile-visibility";
import { createHash } from "node:crypto";
import { DocumentSnapshot, Firestore, Transaction } from "firebase-admin/firestore";
import { HttpsError } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as collections } from "@livve-1/database-types";
import { Constraints, participantConstraints, reciprocal } from "../users/partner-constraints";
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

type EligibleMember = Member & { constraints: Constraints };

function role({ uid, wali, stamp, excluded }: Member): Member {
  return { uid, wali, stamp, excluded };
}

function exclusionsFor(profile: DocumentSnapshot, exclusions: DocumentSnapshot) {
  const stored = exclusions.exists ? exclusions.get("excluded") : [];
  if (!Array.isArray(stored) || !stored.every(validId)) return null;
  const excluded = new Set<string>(stored);
  for (const path of ["blockedUserIds", "blocked_user_ids", "blockedUsers", "privacy.blockedUserIds", "safety.blockedUserIds"]) {
    const raw = profile.get(path);
    if (raw === undefined) continue;
    const ids = typeof raw === "string" ? raw.split(/[,;]/).map(id => id.trim()).filter(Boolean) : raw;
    if (!Array.isArray(ids) || !ids.every(validId)) return null;
    ids.forEach(id => excluded.add(id));
  }
  return [...excluded];
}

export async function member(db: Firestore, tx: Transaction, uid: string): Promise<EligibleMember | null> {
  if (!validId(uid) || process.env.JM_IDENTITY_ENVIRONMENT !== "sandbox") return null;
  const [qa, profile, identity, exclusions, conflictingRole] = await tx.getAll(
    db.collection(collections.QUESTIONS_ANSWERS).doc(uid),
    db.collection(collections.USER_INFO).doc(uid), proofFor(db, uid),
    db.collection("MATCH_EXCLUSIONS").doc(uid), db.collection(collections.WALI_INFO).doc(uid),
  );
  const excluded = exclusionsFor(profile, exclusions);
  if (conflictingRole.exists || !excluded || qa.get("userId") !== uid ||
      profile.get("userId") !== uid || profile.get("matching.enabled") !== true ||
      profile.get("matching.consentVersion") !== "unified-network-v1" ||
      unavailableForMatching(profile)) return null;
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
  if (guardianProfile.get("userId") !== wali || inactive(guardianProfile) ||
      account.get("waliId") !== wali || inactive(account) ||
      !currentAdult(identity, "userId", now) || !currentAdult(guardian, "waliId", now)) return null;
  const firstDay = Math.floor(identity.get("ageProof.checkedAt").toMillis() / 86400000);
  const afterMidnight = firstDay !== Math.floor(now / 86400000);
  const constraints = participantConstraints(profile, identity.get("ageProof.years"), afterMidnight);
  if (!constraints) return null;
  const clock = afterMidnight ? "age-v1:1:1:1" : "age-v1:1:0:1";
  const versions = [version(qa), version(profile), version(identity), digest(relation.id),
    version(relation), version(guardian), clock, version(account), version(guardianProfile), "confirmed-v1"];
  return { uid, wali, excluded, constraints, stamp: digest(JSON.stringify([uid, versions])) };
}

export function pairVersion(a: EligibleMember, b: EligibleMember) {
  if (new Set([a.uid, a.wali, b.uid, b.wali]).size !== 4 ||
      a.excluded.includes(b.uid) || b.excluded.includes(a.uid) ||
      !reciprocal(a.constraints, b.constraints)) return null;
  return digest(JSON.stringify([a.stamp, b.stamp].sort()));
}

function subset(ids: unknown, roles: string[]): ids is string[] {
  return Array.isArray(ids) && ids.length <= roles.length && new Set(ids).size === ids.length &&
    ids.every(id => roles.includes(id));
}

export function both(ids: unknown, left: string, right: string): ids is [string, string] {
  return left !== right && subset(ids, [left, right]) && ids.length === 2;
}

export function validDecision(data: Record<string, unknown>, a: Member, b: Member) {
  const members = [a.uid, b.uid].sort();
  const walis = [a.wali, b.wali].sort();
  return new Set([...members, ...walis]).size === 4 && !data.closed &&
    both(data.members, a.uid, b.uid) && data.members[0] === members[0] &&
    both(data.walis, a.wali, b.wali) && data.walis[0] === walis[0] &&
    subset(data.acceptedBy, members) && data.acceptedBy.length > 0 &&
    subset(data.notify, data.acceptedBy) && subset(data.approvedBy, walis) &&
    (!data.approvedBy.length || data.acceptedBy.length === 2);
}

async function readPair(db: Firestore, tx: Transaction, uid: string, other: string, includeProposals: boolean) {
  const ref = pairRef(db, uid, other);
  const [a, b] = await Promise.all([member(db, tx, uid), member(db, tx, other)]);
  if (!a || !b) throw unavailable();
  const revision = pairVersion(a, b);
  if (!revision) throw unavailable();
  // Read the contested decision last, together with any ranking needed to authorize the write.
  const rankings = includeProposals ? [db.collection(collections.MATCHES).doc(uid)] : [];
  const [snapshot, proposals] = await tx.getAll(ref, ...rankings);
  if (snapshot.get("closed")) throw unavailable();
  const decision = snapshot.get("revision") === revision ? snapshot.data() : undefined;
  if (decision && !validDecision(decision, a, b)) throw unavailable();
  const pair = { a: role(a), b: role(b), revision, decision, ref };
  return { pair, matches: proposals?.get("matches") };
}

export async function currentPair(db: Firestore, tx: Transaction, uid: string, other: string) {
  return (await readPair(db, tx, uid, other, false)).pair;
}

export function pairWithProposals(db: Firestore, tx: Transaction, uid: string, other: string) {
  return readPair(db, tx, uid, other, true);
}

export function mutual(pair: Awaited<ReturnType<typeof currentPair>>) {
  return both(pair.decision?.acceptedBy, pair.a.uid, pair.b.uid);
}

export async function approvedPair(db: Firestore, tx: Transaction, uid: string, other: string) {
  const pair = await currentPair(db, tx, uid, other);
  if (!mutual(pair) || !both(pair.decision?.approvedBy, pair.a.wali, pair.b.wali)) throw unavailable();
  return pair;
}
