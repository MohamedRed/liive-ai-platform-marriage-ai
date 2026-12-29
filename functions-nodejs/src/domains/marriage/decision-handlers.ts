import { getFirestore, Timestamp, FieldValue, Transaction, Firestore } from "firebase-admin/firestore";
import { HttpsError, onCall } from "firebase-functions/v2/https";
import { LEGACY_COLLECTIONS as collections } from "@livve-1/database-types";
import { requestRefresh } from "../users/refresh";
import { requireAuthenticatedUid } from "./request-validation";
import { currentPair, mutual, pairRef, unavailable } from "./pair-evidence";
import { proposalFor } from "./proposals";
import {
  MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX_COLLECTION, parseAcceptMatchPayload, parseDeclineMatchPayload,
  parseUnmatchPayload, nextAcceptance,
} from "./match-acceptance";

export const acceptMatch = onCall(async request => {
  const uid = requireAuthenticatedUid(request.auth);
  const { matchedUserId: other, notifyWali, revision } = parseAcceptMatchPayload(request.data);
  const db = getFirestore();
  await db.runTransaction(async tx => {
    const pair = await currentPair(db, tx, uid, other);
    if (pair.revision !== revision) throw unavailable();
    if (pair.decision?.acceptedBy.includes(uid)) return;
    const snapshot = await tx.get(db.collection(collections.MATCHES).doc(uid));
    const row = proposalFor(snapshot.get("matches"), other);
    if (!row || row.participantStamp !== pair.a.stamp || row.candidateStamp !== pair.b.stamp) {
      throw unavailable();
    }
    const now = Timestamp.now();
    const state = nextAcceptance(pair, notifyWali);
    tx.set(pair.ref, { ...state, updatedAt: now });
    tx.create(db.collection(collections.AUDIT_LOGS).doc(), {
      type: "match_acceptance", actorUserId: uid, pairId: pair.ref.id, createdAt: now,
    });
    if (state.acceptedBy.length !== 2) return;
    for (const [participant, counterpart] of [[pair.a, pair.b], [pair.b, pair.a]]) {
      if (!state.notify.includes(participant.uid)) continue;
      const ref = db.collection(MATCH_ACCEPTANCE_NOTIFICATION_OUTBOX_COLLECTION)
        .doc(revision + "-" + state.members.indexOf(participant.uid));
      tx.create(ref, {
        type: "wali_match_acceptance_requested", userId: participant.uid, matchedUserId: counterpart.uid,
        waliId: participant.wali, revision, status: "pending", attempts: 0, createdAt: now, updatedAt: now,
      });
    }
  });
  return { status: "accepted", chat_id: null };
});

async function close(db: Firestore, tx: Transaction, uid: string, other: string,
  revision: string, action: "declined" | "unmatched" | "wali_declined", actorId: string) {
  const ref = pairRef(db, uid, other);
  const record = await tx.get(ref);
  if (record.get("closed")) {
    if (record.get("revision") === revision && record.get("closed") === action) return;
    throw unavailable();
  }
  // The participant may revoke an existing acceptance even after a pause.
  // A delayed request for a different revision must never close a newer pair.
  if (action === "unmatched" && (record.get("revision") !== revision ||
      !Array.isArray(record.get("acceptedBy")) || !record.get("acceptedBy").includes(uid))) throw unavailable();
  if (action === "declined") {
    const pair = await currentPair(db, tx, uid, other);
    const snapshot = await tx.get(db.collection(collections.MATCHES).doc(uid));
    const row = proposalFor(snapshot.get("matches"), other);
    if (pair.revision !== revision || row?.participantStamp !== pair.a.stamp ||
        row?.candidateStamp !== pair.b.stamp) throw unavailable();
  }
  const [own, peer] = await tx.getAll(...[uid, other].map(id => db.collection(collections.USER_INFO).doc(id)));
  const now = Timestamp.now();
  tx.set(ref, { closed: action, revision, updatedAt: now, members: [uid, other].sort() });
  tx.set(db.collection("MATCH_EXCLUSIONS").doc(uid), { excluded: FieldValue.arrayUnion(other) }, { merge: true });
  for (const profile of [own, peer]) {
    if (profile.get("matching.enabled") === true) requestRefresh(tx, db, profile.id, now);
  }
  tx.create(db.collection(collections.AUDIT_LOGS).doc(), {
    type: "match_" + action, actorUserId: actorId, pairId: ref.id, createdAt: now,
  });
}

export const declineMatch = onCall(async request => {
  const uid = requireAuthenticatedUid(request.auth);
  const { matchedUserId, revision } = parseDeclineMatchPayload(request.data);
  const db = getFirestore();
  await db.runTransaction(tx => close(db, tx, uid, matchedUserId, revision, "declined", uid));
  return { status: "declined", matchedUserId };
});

export const unmatch = onCall(async request => {
  const uid = requireAuthenticatedUid(request.auth);
  const { matchedUserId, revision } = parseUnmatchPayload(request.data);
  const db = getFirestore();
  await db.runTransaction(tx => close(db, tx, uid, matchedUserId, revision, "unmatched", uid));
  return { status: "unmatched", matchedUserId };
});

export const reviewIntroduction = onCall(async request => {
  const wali = requireAuthenticatedUid(request.auth);
  const { userId, matchedUserId, revision, approve } = request.data ?? {};
  if (typeof approve !== "boolean" || !revision) throw new HttpsError("invalid-argument", "Review required.");
  const db = getFirestore();
  await db.runTransaction(async tx => {
    const pair = await currentPair(db, tx, userId, matchedUserId);
    if (revision !== pair.revision || !mutual(pair) || pair.a.wali !== wali) throw unavailable();
    if (!approve) return close(db, tx, userId, matchedUserId, revision, "wali_declined", wali);
    if (pair.decision?.approvedBy.includes(wali)) return;
    const now = Timestamp.now();
    tx.update(pair.ref, { approvedBy: FieldValue.arrayUnion(wali), updatedAt: now });
    tx.create(db.collection(collections.AUDIT_LOGS).doc(), {
      type: "wali_approval", actorUserId: wali, pairId: pair.ref.id, createdAt: now,
    });
  });
  return { recorded: true };
});
