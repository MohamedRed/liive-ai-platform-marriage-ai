import { Firestore, getFirestore, Transaction } from "firebase-admin/firestore";
import { CallableRequest, HttpsError, onCall } from "firebase-functions/v2/https";
import { z } from "zod";
import { LEGACY_COLLECTIONS as collections } from "@livve-1/database-types";
import { currentPair, decisions, mutual, member, pairRef, pairVersion, validDecision, validId } from "./pair-evidence";
import { reviewableRows } from "./account-handlers";
import { verifiedParticipant } from "./interview-access";
import { requireVerifiedUid } from "./request-validation";

type Proposal = { participantStamp: string; candidateStamp: string; ai_score: number };

function uniqueRows(rows: unknown) {
  const seen = new Set<string>();
  const scores = new Map<string, Proposal>();
  for (const row of Array.isArray(rows) ? rows : []) {
    if (!validId(row?.id)) continue;
    if (seen.has(row.id)) {
      scores.delete(row.id);
      continue;
    }
    seen.add(row.id);
    if (typeof row.ai_score !== "number" || !Number.isFinite(row.ai_score) ||
        row.ai_score < 0 || row.ai_score > 100 || typeof row.participantStamp !== "string" ||
        typeof row.candidateStamp !== "string" || !/^[a-f0-9]{64}$/.test(row.participantStamp) ||
        !/^[a-f0-9]{64}$/.test(row.candidateStamp)) continue;
    scores.set(row.id, row);
  }
  return scores;
}

export function proposalFor(rows: unknown, id: string) {
  return uniqueRows(rows).get(id);
}

export async function overview(db: Firestore, tx: Transaction, uid: string) {
  const [result, accepted] = await Promise.all([
    tx.get(db.collection(collections.MATCHES).doc(uid)),
    tx.get(db.collection(decisions).where("acceptedBy", "array-contains", uid)),
  ]);
  const rows = result.get("matches");
  const owner = await member(db, tx, uid);
  if (!owner) return [];
  const scores = uniqueRows(rows);
  for (const [id, row] of scores) {
    if (row.participantStamp !== owner.stamp || id === uid) scores.delete(id);
  }
  // A refresh may reorder or drop an accepted pair. Retain access to its
  // current decision independently, without reusing any superseded score.
  const candidates = new Set(scores.keys());
  for (const record of accepted.docs) {
    const members = record.get("members");
    if (!Array.isArray(members) || members.length !== 2 || !members.includes(uid)) continue;
    const id = members.find(key => key !== uid);
    if (validId(id) && record.id === pairRef(db, uid, id).id) candidates.add(id);
  }
  const visible = [];
  for (const id of candidates) {
    const other = await member(db, tx, id);
    if (!other) continue;
    const revision = pairVersion(owner, other);
    if (!revision) continue;
    const record = await tx.get(pairRef(db, uid, id));
    if (record.get("closed")) continue;
    const state = record.get("revision") === revision ? record.data() : undefined;
    if (state && !validDecision(state, owner, other)) continue;
    const hasAccepted = state?.acceptedBy?.includes(uid) === true;
    const score = scores.get(id);
    const compatibility = score?.candidateStamp === other.stamp ? score.ai_score : null;
    if (compatibility === null && !hasAccepted) continue;
    visible.push({ id, revision, compatibility, accepted: hasAccepted,
      introduced: hasAccepted && state?.acceptedBy?.includes(id) === true &&
        state?.approvedBy?.includes(other.wali) === true && state?.approvedBy?.includes(owner.wali) === true });
  }
  return visible;
}

function reader(request: CallableRequest) {
  const uid = requireVerifiedUid(request.auth);
  if (!z.object({}).strict().safeParse(request.data).success) {
    throw new HttpsError("invalid-argument", "No account selector is allowed.");
  }
  return uid;
}

export const getMatchSummary = onCall(async request => {
  const uid = reader(request);
  const db = getFirestore();
  return db.runTransaction(async tx => {
    await verifiedParticipant(tx, db, uid);
    const answered = (await reviewableRows(tx, db, uid)).filter(row => row.confirmed).length;
    const matches = await overview(db, tx, uid);
    const scores = matches.flatMap(row => row.compatibility === null ? [] : [row.compatibility]);
    return { answered, proposals: matches.length, compatibility: scores.length ? Math.max(...scores) : null };
  }, { readOnly: true });
});

export const getMatchOverview = onCall(async request => {
  const uid = reader(request);
  const db = getFirestore();
  return db.runTransaction(tx => overview(db, tx, uid), { readOnly: true });
});

export const getWaliReviews = onCall(async request => {
  const uid = reader(request);
  const db = getFirestore();
  return db.runTransaction(async tx => {
    const records = await tx.get(db.collection(decisions).where("walis", "array-contains", uid));
    const reviews = [];
    for (const record of records.docs) {
      const members = record.get("members");
      if (!Array.isArray(members) || members.length !== 2) continue;
      const [left, right] = members;
      try {
        const pair = await currentPair(db, tx, left, right);
        if (pair.ref.id !== record.id || !mutual(pair) || ![pair.a.wali, pair.b.wali].includes(uid)) continue;
        const [own, other] = pair.a.wali === uid ? [left, right] : [right, left];
        reviews.push({ userId: own, matchedUserId: other, revision: pair.revision,
          approved: pair.decision?.approvedBy.includes(uid) === true,
          introduced: [pair.a.wali, pair.b.wali].every(wali => pair.decision?.approvedBy.includes(wali)) });
      } catch (error) {
        if (!(error instanceof HttpsError) || error.code !== "failed-precondition") throw error;
      }
    }
    return reviews;
  }, { readOnly: true });
});
